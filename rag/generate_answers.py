from app.llm import llm
from app.prompts import ANSWER_PROMPT


def generate_answer(question: str, context: str) -> str:
    """
    Generate an answer using only the retrieved context.
    """

    if not context.strip():
        return "I could not find this information in the documents I have."

    prompt = ANSWER_PROMPT.format(
        facts=context,
        question=question
    )

    response = llm.invoke(prompt)

    answer = response.content.strip()

    # Normalize unusual Unicode spaces.
    answer = answer.replace("\u202f", " ")
    answer = answer.replace("\u00a0", " ")

    return answer