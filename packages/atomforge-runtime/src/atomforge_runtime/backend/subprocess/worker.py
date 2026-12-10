from __future__ import annotations

from dataclasses import dataclass

import sys
import time
import traceback
from typing import Any, TextIO

from pydantic import ValidationError

from atomforge_runtime.resources import (
    discover_system_resources,
    resolve_resources,
    SystemResources,
)
from atomforge_core.protocol.diagnostics import WorkerDiagnostics
from atomforge_core.protocol.session import model_session_key
from atomforge_runtime.backend.subprocess.capture import (
    CapturedOutput,
    capture_output,
    isolate_protocol_streams,
)
from atomforge_core.model.executor import ModelExecutor
from atomforge_core.model.spec import ModelSpec
from atomforge_core.task.executability import CompatibilityCheck, ExecutionRoute
from atomforge_core.task.executor import TaskExecutionContext, TaskExecutor
from atomforge_core.task.spec import TaskSpec
from atomforge_runtime.registry.model.model_registration import ModelRegistration
from atomforge_runtime.registry.model.model_registry import ModelRegistry

from atomforge_runtime.registry.task.task_registry import TaskRegistry
from atomforge_core.resources.resource_models import ResolvedResources
from atomforge_runtime.task.resolution import resolve_worker_execution
from atomforge_runtime.structure_support import (
    SupportCheckedExecutor,
    variant_info_for,
)
from atomforge_core.structure_support import UnsupportedStructureError

from atomforge_core.protocol.core import (
    read_request,
    write_response,
)
from atomforge_core.protocol.request import (
    RequestMessage,
    ShutdownRequest,
    TaskRequest,
    InitModelRequest,
)
from atomforge_core.protocol.response import (
    ResponseMessage,
    InitModelResponse,
    TaskResponse,
    ShutdownResponse,
    ErrorResponse,
    IncompatibilityResponse,
)


@dataclass
class ModelSession:
    model_executor: ModelExecutor
    resolved_resources: ResolvedResources
    kind: str


class SubprocessWorker:
    def __init__(
        self,
        stdin: TextIO,
        stdout: TextIO,
        stderr: TextIO,
        name: str,
        task_registry: TaskRegistry,
        model_registry: ModelRegistry,
        system_resources: SystemResources,
        capture_fd_level: bool = False,
    ) -> None:
        """
        ``capture_fd_level`` additionally captures output written directly to
        file descriptors 1 and 2 (native code) while handling a request. Only
        enable it in a dedicated worker process (see :func:`main`).
        """
        self._stdin = stdin
        self._stdout = stdout
        self._stderr = stderr
        self._name = name
        self._task_registry = task_registry
        self._model_registry = model_registry
        self._system_resources = system_resources

        self._capture_fd_level = capture_fd_level

        self._model_sessions: dict[str, ModelSession] = {}

    def run(self) -> int:
        loop_count = 0

        while True:
            loop_count += 1
            try:
                request = read_request(self._stdin)
            except ValidationError as exc:
                self._log(f"invalid request: {exc}")
                return 1

            if request is None:
                self._log("stdin closed")
                return 0

            response, should_exit = self._handle_request(request)
            write_response(self._stdout, response)

            if should_exit:
                return 0

    def _shutdown_case(self, request: ShutdownRequest) -> tuple[ShutdownResponse, bool]:
        return ShutdownResponse(
            request_id=request.request_id,
            message="worker shutting down",
        ), True

    def _task_execution_case(
        self, request: TaskRequest
    ) -> tuple[TaskResponse | IncompatibilityResponse | ErrorResponse, bool]:
        started = time.perf_counter()
        error: Exception | None = None
        response = None
        with capture_output(fd_level=self._capture_fd_level) as captured:
            try:
                response = self._execute_task(request)
            except Exception as exc:
                error = exc
        diagnostics = self._diagnostics(captured, started)

        if error is not None:
            traceback.print_exception(error, file=self._stderr)
            return self._failed_execution_case(request.request_id, error, diagnostics)

        assert response is not None  # set whenever no error was raised
        return response.model_copy(update={"diagnostics": diagnostics}), False

    @staticmethod
    def _diagnostics(captured: CapturedOutput, started: float) -> WorkerDiagnostics:
        return WorkerDiagnostics(
            warnings=captured.warnings,
            output=captured.output,
            output_truncated=captured.output_truncated,
            duration_s=time.perf_counter() - started,
        )

    def _failed_execution_case(
        self,
        request_id: str,
        exc: Exception,
        diagnostics: WorkerDiagnostics | None = None,
    ) -> tuple[ErrorResponse, bool]:
        return ErrorResponse(
            request_id=request_id,
            error=f"{type(exc).__name__}: {exc}",
            traceback="".join(
                traceback.format_exception(type(exc), exc, exc.__traceback__)
            ),
            diagnostics=diagnostics,
        ), False

    def _handle_request(self, request: RequestMessage) -> tuple[ResponseMessage, bool]:
        if isinstance(request, ShutdownRequest):
            return self._shutdown_case(request)
        if isinstance(request, InitModelRequest):
            return self._init_model_case(request)
        if isinstance(request, TaskRequest):
            return self._task_execution_case(request)
        # Not reachable for a validated request; kept for anything else.
        return ErrorResponse(
            request_id=getattr(request, "request_id", ""),
            error=f"unknown operation: {getattr(request, 'operation', None)}",
        ), False

    def _init_model_case(
        self, request: InitModelRequest
    ) -> tuple[InitModelResponse | ErrorResponse, bool]:
        started = time.perf_counter()
        error: Exception | None = None
        with capture_output(fd_level=self._capture_fd_level) as captured:
            try:
                model_executor, resolved_resources = self._create_model_executor(
                    request
                )
                model_session_id = self._get_model_session_id(request)
            except Exception as exc:
                error = exc
        diagnostics = self._diagnostics(captured, started)

        if error is not None:
            traceback.print_exception(error, file=self._stderr)
            return self._failed_execution_case(request.request_id, error, diagnostics)

        self._model_sessions[model_session_id] = ModelSession(
            model_executor=model_executor,
            resolved_resources=resolved_resources,
            kind=request.model_kind,
        )

        return InitModelResponse(
            request_id=request.request_id,
            model_session_id=model_session_id,
            resolved_resources=resolved_resources,
            diagnostics=diagnostics,
        ), False

    def _get_model_spec(self, request: InitModelRequest) -> ModelSpec:
        model_registration = self._model_registry.get(request.model_kind)
        model_spec = model_registration.model_spec.model_validate(request.model_payload)
        return model_spec

    def _get_model_session_id(self, request: InitModelRequest) -> str:
        model_spec = self._get_model_spec(request)
        model_session_id = model_session_key(model_spec, request.exec_resources)
        return model_session_id

    def _get_model_session(self, model_session_id: str) -> ModelSession:
        model_session = self._model_sessions.get(model_session_id)
        if model_session is None:
            raise ValueError(f"unknown model session id: {model_session_id}")
        return model_session

    def _get_model_executor(self, model_session_id: str) -> ModelExecutor:
        model_session = self._get_model_session(model_session_id)
        return model_session.model_executor

    def _create_model_executor(
        self, request: InitModelRequest
    ) -> tuple[ModelExecutor, ResolvedResources]:
        model_registration = self._model_registry.get(request.model_kind)
        model_spec = model_registration.model_spec.model_validate(request.model_payload)
        weights = getattr(model_spec, "weights", None)
        if weights is not None:
            weights.verify()

        probe = model_registration.load_probe()
        if probe is not None:
            probe_result = probe(model_spec)
        else:
            probe_result = None

        resource_capabilities = model_registration.load_resource_capabilities(
            model_spec
        )
        resolved_resources = resolve_resources(
            exec_resources=request.exec_resources,
            system_resources=self._system_resources,
            resource_caps=resource_capabilities,
            probe_result=probe_result,
        )

        model_executor = model_registration.load_executor_class()(
            model_spec, resolved_resources
        )
        model_executor = SupportCheckedExecutor(
            model_executor, variant_info_for(model_registration, model_spec)
        )

        return model_executor, resolved_resources

    def _resolve_task(
        self, request: TaskRequest
    ) -> tuple[
        TaskSpec,
        TaskExecutionContext,
        ExecutionRoute,
        type[TaskExecutor],
        CompatibilityCheck,
    ]:
        task_registration = self._task_registry.get(request.task_kind)
        task_spec = task_registration.spec_model.model_validate(request.task_payload)

        context = self._build_task_execution_context(request, task_spec)
        model_registration = self._get_model_registration_for_task(request, task_spec)
        route, task_executor_cls, compatibility = resolve_worker_execution(
            task_spec,
            task_registration,
            model_registration,
            context,
        )
        return task_spec, context, route, task_executor_cls, compatibility

    def _get_model_registration_for_task(
        self, request: TaskRequest, task_spec: TaskSpec
    ) -> ModelRegistration[Any] | None:
        if not task_spec.requires_model:
            return None
        if request.model_session_id is None:
            raise ValueError(
                f"Task of kind {task_spec.kind} requires a model session, but none was provided"
            )
        model_kind = self._get_model_session(request.model_session_id).kind
        return self._model_registry.get(model_kind)

    def _build_task_execution_context(
        self, request: TaskRequest, task_spec: TaskSpec
    ) -> TaskExecutionContext:
        if not task_spec.requires_model:
            return TaskExecutionContext(model_executor=None, resolved_resources=None)

        if request.model_session_id is None:
            raise ValueError(
                f"Task of kind {task_spec.kind} requires a model session, but none was provided"
            )

        model_session = self._get_model_session(request.model_session_id)
        return TaskExecutionContext(
            model_executor=model_session.model_executor,
            resolved_resources=model_session.resolved_resources,
        )

    def _execute_task(
        self, request: TaskRequest
    ) -> TaskResponse | IncompatibilityResponse:

        task_spec, context, route, task_executor_cls, compatibility = (
            self._resolve_task(request)
        )
        if not compatibility.ok:
            return IncompatibilityResponse(
                request_id=request.request_id,
                task_kind=request.task_kind,
                reason=compatibility.reason
                or "Task spec is not compatible with the selected executor",
                route_kind=route.route_kind.value,
            )
        task_executor = task_executor_cls()
        try:
            task_result = task_executor.execute(task_spec, context)
        except UnsupportedStructureError as exc:
            return IncompatibilityResponse(
                request_id=request.request_id,
                task_kind=request.task_kind,
                reason=str(exc),
                route_kind=route.route_kind.value,
            )

        return TaskResponse(
            request_id=request.request_id,
            task_kind=request.task_kind,
            result_payload=task_result.model_dump(),
        )

    def _log(self, message: str) -> None:
        print(f"worker[{self._name}]: {message}", file=self._stderr, flush=True)


def main(name: str) -> int:  # pragma: no cover
    # First thing: nothing but the worker itself may write to the protocol pipe.
    streams = isolate_protocol_streams()

    task_registry = TaskRegistry.default()
    model_registry = ModelRegistry.default()
    system_resources = discover_system_resources()

    worker = SubprocessWorker(
        stdin=streams.stdin,
        stdout=streams.stdout,
        stderr=sys.stderr,
        name=name,
        task_registry=task_registry,
        model_registry=model_registry,
        system_resources=system_resources,
        capture_fd_level=True,
    )
    return worker.run()


if __name__ == "__main__":  # pragma: no cover
    import sys

    name = sys.argv[1]
    raise SystemExit(main(name))
