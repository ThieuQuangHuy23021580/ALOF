from __future__ import annotations

import pytest

from backend.application.runtime.runtime_context import (
    RuntimeContext,
)
from backend.application.services.llm_service import (
    LLMService,
)
from backend.components.mentor.mentor_component import (
    MentorComponent,
)
from backend.core.component_context import (
    ComponentContext,
)
from backend.core.component_result import (
    ComponentResult,
)
from backend.core.dependency_context import (
    DependencyContext,
)
from backend.domain.artifact.artifact_type import (
    ArtifactType,
)
from backend.domain.workflow.workflow import (
    Workflow,
)
from backend.domain.workflow.workflow_node import (
    WorkflowNode,
)


# ==========================================================
# Fake LLM Provider
# ==========================================================

class FakeLLMProvider:
    """Fake provider for testing MentorComponent."""

    def generate(
        self,
        messages: list[dict[str, str]],
    ) -> str:

        return """
        {
            "title": "Python Basics",
            "content": "Python is a high-level programming language.",
            "summary": "Introduction to Python."
        }
        """


# ==========================================================
# Helpers
# ==========================================================

def create_mentor_context(
    llm: LLMService | None = None,
) -> ComponentContext:

    workflow = Workflow()

    node = WorkflowNode(
        id="step_1",
        component_id="mentor",
        objective="Explain Python",
        expected_output="Lesson",
    )

    workflow.add_node(
        node,
    )

    runtime = RuntimeContext(
        workflow=workflow,
    )

    if llm is not None:

        return ComponentContext(
            runtime=runtime,
            node=node,
            dependencies=DependencyContext(
                dependencies={
                    "llm": llm,
                },
            ),
        )

    return ComponentContext(
        runtime=runtime,
        node=node,
    )


# ==========================================================
# Mentor Component Execution
# ==========================================================

def test_mentor_component_execution():

    llm = LLMService(
        provider=FakeLLMProvider(),
    )

    component = MentorComponent()

    context = create_mentor_context(
        llm=llm,
    )

    result = component.invoke(
        context,
    )

    assert isinstance(
        result,
        ComponentResult,
    )

    assert (
        result.artifact.type
        == ArtifactType.LESSON
    )

    assert (
        result.artifact.title
        == "Python Basics"
    )

    assert (
        result.artifact.content
        == "Python is a high-level programming language."
    )

    assert (
        result.artifact.summary
        == "Introduction to Python."
    )

    assert (
        result.artifact.producer
        == "mentor"
    )


# ==========================================================
# Dependency Injection
# ==========================================================

def test_mentor_component_requires_llm_dependency():

    component = MentorComponent()

    context = create_mentor_context()

    with pytest.raises(
        TypeError,
        match="LLMService",
    ):
        component.invoke(
            context,
        )


def test_mentor_component_uses_llm_dependency_from_context():

    llm = LLMService(
        provider=FakeLLMProvider(),
    )

    component = MentorComponent()

    context = create_mentor_context(
        llm=llm,
    )

    result = component.invoke(
        context,
    )

    assert result.artifact is not None

    assert result.artifact.producer == "mentor"

    assert result.artifact.type == (
        ArtifactType.LESSON
    )


# ==========================================================
# Invalid LLM Response
# ==========================================================

class InvalidJSONProvider:

    def generate(
        self,
        messages: list[dict[str, str]],
    ) -> str:

        return "not valid json"


def test_mentor_component_rejects_invalid_json():

    llm = LLMService(
        provider=InvalidJSONProvider(),
    )

    component = MentorComponent()

    context = create_mentor_context(
        llm=llm,
    )

    with pytest.raises(
        ValueError,
        match="Invalid JSON response",
    ):
        component.invoke(
            context,
        )


# ==========================================================
# Invalid Artifact Payload
# ==========================================================

class InvalidSchemaProvider:

    def generate(
        self,
        messages: list[dict[str, str]],
    ) -> str:

        return """
        {
            "title": "Python Basics"
        }
        """


def test_mentor_component_rejects_invalid_schema():

    llm = LLMService(
        provider=InvalidSchemaProvider(),
    )

    component = MentorComponent()

    context = create_mentor_context(
        llm=llm,
    )

    with pytest.raises(
        ValueError,
        match="Invalid response schema",
    ):
        component.invoke(
            context,
        )