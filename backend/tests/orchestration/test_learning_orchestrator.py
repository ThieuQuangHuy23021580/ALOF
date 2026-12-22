from __future__ import annotations

import pytest

from backend.application.orchestration.execution_request import (
    ExecutionRequest,
)
from backend.application.orchestration.learning_orchestrator import (
    LearningOrchestrator,
)
from backend.application.planning.llm_sequential_planner import (
    LLMSequentialPlanner,
)
from backend.application.planning.sequential_workflow_builder import (
    SequentialWorkflowBuilder,
)
from backend.application.routing.llm_intent_recognizer import (
    LLMIntentRecognizer,
)
from backend.application.routing.llm_router import (
    LLMRouter,
)
from backend.application.runtime.sequential_runtime import (
    SequentialRuntime,
)
from backend.application.services.llm_service import (
    LLMService,
)
from backend.components.mentor.mentor_component import (
    MentorComponent,
)
from backend.components.research.research_component import (
    ResearchComponent,
)
from backend.core.component_registry import (
    ComponentRegistry,
)
from backend.domain.artifact.artifact_type import (
    ArtifactType,
)
from backend.domain.student.student import (
    Student,
)


@pytest.mark.real_llm
def test_real_learning_orchestrator():

    # ==========================================================
    # Registry
    # ==========================================================

    ComponentRegistry.clear()

    ComponentRegistry.register(
        ResearchComponent,
    )

    ComponentRegistry.register(
        MentorComponent,
    )

    # ==========================================================
    # Student
    # ==========================================================

    student = Student(
        id="benchmark_student",
        display_name="Benchmark Student",
    )

    # ==========================================================
    # Learner request
    # ==========================================================

    message = (
        "Phân tích REST và GraphQL, "
        "sau đó giải thích nên sử dụng công nghệ nào "
        "trong từng trường hợp."
    )

    request = ExecutionRequest(
        student=student,
        message=message,
    )

    # ==========================================================
    # Shared LLM service
    # ==========================================================

    llm = LLMService()

    # ==========================================================
    # Router
    # ==========================================================

    router = LLMRouter(
        recognizer=LLMIntentRecognizer(
            llm=llm,
        ),
    )

    # ==========================================================
    # Planner
    # ==========================================================

    planner = LLMSequentialPlanner(
        llm=llm,
    )

    # ==========================================================
    # Workflow builder
    # ==========================================================

    workflow_builder = (
        SequentialWorkflowBuilder()
    )

    # ==========================================================
    # Runtime
    # ==========================================================

    runtime = SequentialRuntime(
        dependencies={
            "llm": llm,
        },
    )

    # ==========================================================
    # Orchestrator
    # ==========================================================

    orchestrator = LearningOrchestrator(
        router=router,
        planner=planner,
        workflow_builder=workflow_builder,
        runtime=runtime,
    )

    # ==========================================================
    # Reset LLM counter
    # ==========================================================

    llm.reset_call_count()

    # ==========================================================
    # Execute complete pipeline
    # ==========================================================

    result = orchestrator.execute(
        request,
    )

    llm_calls = llm.call_count

    # ==========================================================
    # Result assertions
    # ==========================================================

    assert result is not None

    assert result.status.value == "completed"

    # ==========================================================
    # Execution order
    # ==========================================================

    assert result.execution_order

    assert result.execution_order == [
        "step_1",
        "step_2",
    ]

    # ==========================================================
    # Research artifact
    #
    # Artifacts are keyed by workflow step ID.
    # ==========================================================

    assert "step_1" in result.artifacts

    research_artifact = (
        result.artifacts["step_1"]
    )

    assert (
        research_artifact.type
        == ArtifactType.RESEARCH
    )

    assert (
        research_artifact.producer
        == "research"
    )

    assert research_artifact.content

    # ==========================================================
    # Mentor artifact
    #
    # Artifacts are keyed by workflow step ID.
    # ==========================================================

    assert "step_2" in result.artifacts

    mentor_artifact = (
        result.artifacts["step_2"]
    )

    assert (
        mentor_artifact.type
        == ArtifactType.LESSON
    )

    assert (
        mentor_artifact.producer
        == "mentor"
    )

    assert mentor_artifact.content

    # ==========================================================
    # Final artifact
    # ==========================================================

    assert result.final_artifact is not None

    assert (
        result.final_artifact.type
        == ArtifactType.LESSON
    )

    assert (
        result.final_artifact.producer
        == "mentor"
    )

    assert result.final_artifact.content

    # ==========================================================
    # LLM usage
    #
    # Expected minimum:
    #
    # 1. Router / Intent recognition
    # 2. Sequential Planner
    # 3. Research component
    # 4. Mentor component
    #
    # Therefore normally >= 4.
    # ==========================================================

    assert llm_calls >= 4

    # ==========================================================
    # Benchmark output
    # ==========================================================

    print(
        "\n"
        "======================================================"
    )

    print(
        "       REAL END-TO-END ORCHESTRATOR TEST"
    )

    print(
        "======================================================"
    )

    print(
        f"Status: "
        f"{result.status.value}"
    )

    print(
        f"Execution order: "
        f"{result.execution_order}"
    )

    print(
        f"LLM calls: "
        f"{llm_calls}"
    )

    print(
        f"Duration: "
        f"{result.duration:.3f}s"
        if result.duration is not None
        else "Duration: None"
    )

    print(
        "\n--- Research Artifact ---"
    )

    print(
        research_artifact.content
    )

    print(
        "\n--- Mentor Artifact ---"
    )

    print(
        mentor_artifact.content
    )

    print(
        "\n--- Final Artifact ---"
    )

    print(
        result.final_artifact.content
    )

    print(
        "======================================================"
    )