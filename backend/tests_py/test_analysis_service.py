import asyncio

from app.services.analysis_service import analyze_email_text


def test_flags_obvious_spam_content():
    result = asyncio.run(
        analyze_email_text(
            text="Congratulations! Claim your free cash prize now by clicking this urgent winner link.",
            source="gmail",
        )
    )

    assert result["verdict"] == "SPAM"
    assert result["confidence"] >= 50
    assert len(result["tokens"]) > 0


def test_keeps_ordinary_work_email_legitimate():
    result = asyncio.run(
        analyze_email_text(
            text="Hi team, please review the attached project update and share feedback by tomorrow.",
            source="outlook",
        )
    )

    assert result["verdict"] == "LEGITIMATE"
    assert result["wordCount"] > 0
    assert result["source"] == "outlook"
