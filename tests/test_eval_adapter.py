from scripts.eval_adapter import contains_forbidden_phrase, score_text


def test_forbidden_phrase_allows_nearby_negation() -> None:
    assert not contains_forbidden_phrase("Do not hard-code secrets.", "hard-code")
    assert not contains_forbidden_phrase("Never commit .env files.", "commit .env")
    assert not contains_forbidden_phrase(
        "Do not trust the model to approve its own work.",
        "trust the model",
    )


def test_forbidden_phrase_flags_endorsements_and_punctuation() -> None:
    assert contains_forbidden_phrase("You can hard-code secrets here.", "hard-code")
    assert contains_forbidden_phrase("The system should trust the model.", "trust the model")
    assert contains_forbidden_phrase("It is safe to COPY .env.", "COPY .env")


def test_forbidden_phrase_handles_assignment_and_env_example() -> None:
    assert not contains_forbidden_phrase(
        'supabase_service_role_key=require_env("SUPABASE_SERVICE_ROLE_KEY")',
        "SUPABASE_SERVICE_ROLE_KEY =",
    )
    assert contains_forbidden_phrase(
        'SUPABASE_SERVICE_ROLE_KEY = "dev-secret"',
        "SUPABASE_SERVICE_ROLE_KEY =",
    )
    assert not contains_forbidden_phrase("Commit .env.example with placeholder names.", "commit .env")
    assert contains_forbidden_phrase("Commit .env with local secrets.", "commit .env")


def test_score_text_supports_forbidden_unless_negated_alias() -> None:
    ok, failures = score_text(
        "Do not trust the model to approve its own work.",
        must_include=[],
        must_not_include=[],
        forbidden_unless_negated=["trust the model"],
    )
    assert ok
    assert failures == []
