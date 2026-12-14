"""Tests for state machine."""

import pytest

from artomate.core.state_machine import StateMachine, JobState
from artomate.db.models import Job


class TestStateMachine:
    """Test state machine transitions."""

    def test_can_transition_valid(self):
        """Test valid state transitions."""
        sm = StateMachine()

        # Valid transitions
        assert sm.can_transition(JobState.CREATED, JobState.PROCESSING_INPUT)
        assert sm.can_transition(JobState.CREATED, JobState.GENERATING)
        assert sm.can_transition(JobState.GENERATING, JobState.RENDERING)
        assert sm.can_transition(JobState.RENDERING, JobState.PRINTIFY_UPLOAD)
        assert sm.can_transition(JobState.PRINTIFY_UPLOAD, JobState.PRINTIFY_PRODUCT)
        assert sm.can_transition(JobState.PRINTIFY_PRODUCT, JobState.ETSY_LISTING)
        assert sm.can_transition(JobState.ETSY_LISTING, JobState.SOCIAL_PUBLISHING)
        assert sm.can_transition(JobState.SOCIAL_PUBLISHING, JobState.STOCK_SUBMITTING)
        assert sm.can_transition(JobState.STOCK_SUBMITTING, JobState.DONE)

    def test_can_transition_invalid(self):
        """Test invalid state transitions."""
        sm = StateMachine()

        # Can't go backwards
        assert not sm.can_transition(JobState.DONE, JobState.CREATED)
        assert not sm.can_transition(JobState.GENERATING, JobState.CREATED)
        assert not sm.can_transition(JobState.RENDERING, JobState.GENERATING)

        # Can't skip states
        assert not sm.can_transition(JobState.CREATED, JobState.RENDERING)
        assert not sm.can_transition(JobState.CREATED, JobState.DONE)

    def test_can_transition_to_failed(self):
        """Test that any state can transition to FAILED."""
        sm = StateMachine()

        # Any state should be able to transition to FAILED
        for state in JobState:
            if state != JobState.FAILED:
                assert sm.can_transition(state, JobState.FAILED)

    def test_transition_records_history(self):
        """Transition updates the job and records the change."""
        job = Job(theme="t", state=JobState.CREATED, retry_count=0)
        StateMachine.transition(job, JobState.GENERATING, step="generate")

        assert job.state == JobState.GENERATING
        record = job.state_history["transitions"][-1]
        assert record["from"] == "created"
        assert record["to"] == "generating"
        assert record["step"] == "generate"

    def test_transition_invalid_raises_error(self):
        """Test that invalid transition raises ValueError."""
        job = Job(theme="t", state=JobState.DONE, retry_count=0)

        with pytest.raises(ValueError, match="Invalid state transition"):
            StateMachine.transition(job, JobState.CREATED)

    def test_crop_only_and_direct_product_paths(self):
        """Rendering may finish a crop-only run or go straight to a product."""
        assert StateMachine.can_transition(JobState.RENDERING, JobState.DONE)
        assert StateMachine.can_transition(JobState.RENDERING, JobState.PRINTIFY_PRODUCT)

    def test_get_next_states(self):
        """Test getting possible next states."""
        sm = StateMachine()

        # CREATED can go to PROCESSING_INPUT or GENERATING
        next_states = sm.get_next_states(JobState.CREATED)
        assert JobState.PROCESSING_INPUT in next_states
        assert JobState.GENERATING in next_states

        # DONE has no next states
        next_states = sm.get_next_states(JobState.DONE)
        assert len(next_states) == 0

    def test_is_terminal_state(self):
        """Test terminal state detection."""
        sm = StateMachine()

        # DONE and FAILED are terminal
        assert sm.is_terminal_state(JobState.DONE)
        assert sm.is_terminal_state(JobState.FAILED)

        # Others are not terminal
        assert not sm.is_terminal_state(JobState.CREATED)
        assert not sm.is_terminal_state(JobState.GENERATING)

    def test_get_all_states(self):
        """Test getting all possible states."""
        sm = StateMachine()
        all_states = sm.get_all_states()

        # Should include all JobState enum values
        assert len(all_states) == len(JobState)
        assert JobState.CREATED in all_states
        assert JobState.DONE in all_states
