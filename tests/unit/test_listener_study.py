"""Verify blind decoding, ties, skips and duplicate ballot handling."""

from uuid import UUID

import pytest

from musegraph.evaluation.listener_study import Ballot, Rating, StudyKey, analyze_ballots


def test_analyze_listener_exports() -> None:
    key = StudyKey.model_validate(
        {
            "study": "pilot",
            "trials": [
                {"id": trial, "passage": {"clip": "p"}, "whole_track": {"clip": "w"}}
                for trial in ("first", "second")
            ],
        }
    )
    a = Ballot(
        study="pilot",
        session=UUID(int=1),
        responses=[
            Rating(id="first", order=("w", "p"), choice="b"),
            Rating(id="second", order=("p", "w"), choice="tie"),
        ],
    )
    b = Ballot(
        study="pilot",
        session=UUID(int=2),
        responses=[
            Rating(id="second", order=("w", "p"), choice="a"),
            Rating(id="first", order=("p", "w"), choice="skip"),
        ],
    )
    report = analyze_ballots(key, [a, b, a])
    assert report["ballots"] == 2
    assert report["listeners_with_ratings"] == 2
    assert report["choice_counts"] == {"passage": 1, "whole_track": 1, "tie": 1, "skip": 1}
    assert report["listener_mean_passage_preference"] == 0.375
    assert report["preferred_positions"] == {"a": 1, "b": 1}
    with pytest.raises(ValueError, match="Conflicting exports"):
        analyze_ballots(key, [a, b.model_copy(update={"session": a.session})])
    with pytest.raises(ValueError, match="Invalid candidate order"):
        analyze_ballots(
            key,
            [
                a.model_copy(
                    update={
                        "responses": [
                            Rating(id="first", order=("w", "x"), choice="b"),
                            a.responses[1],
                        ]
                    }
                )
            ],
        )
