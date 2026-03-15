def format_feedback_html(results: list[dict]) -> str:
    """Generate an HTML feedback block for all questions after quiz submission."""
    lines: list[str] = []
    for r in results:
        correct = r["is_correct"]
        icon = "✓" if correct else "✗"
        color = "#2d7a2d" if correct else "#8b0000"
        bg = "#e8f5e9" if correct else "#ffebee"
        border = "#4caf50" if correct else "#f44336"

        wrong_note = (
            ""
            if correct
            else (
                f'<br><span style="color:{color}">Correct answer: '
                f"<strong>{r['correct_answer']}</strong></span>"
            )
        )

        lines.append(
            f'<div style="background:{bg};border-left:4px solid {border};'
            f'padding:10px 14px;margin:6px 0;border-radius:4px;">'
            f'<strong style="color:{color}">{icon} Q{r["question_id"]}: '
            f'{r["question_text"]}</strong><br>'
            f'Your answer: <em>{r["user_answer"] or "(no answer)"}</em>'
            f"{wrong_note}</div>"
        )
    return "".join(lines)
