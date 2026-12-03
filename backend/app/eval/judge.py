"""LLM judge for open-text answers.

The judge model is configurable (eval_judge_model). A model different from the
answering one avoids self-preference bias (LLM judges favor their own family);
when the free tier leaves no alternative, the answering model judges and the
report flags it. Only open-text questions are judged; numbers, refusals and
citations are checked by rules.
"""

from typing import Literal

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.llm.provider import GeminiProvider, LLMNotConfigured

VERDICT_SCORE = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}


class JudgeVerdict(BaseModel):
    verdict: Literal["correct", "partial", "incorrect"] = Field(
        description="correct: cobre os pontos-chave sem erro; partial: acerta parte; "
        "incorrect: erra ou contradiz a referência"
    )
    missing_points: list[str] = Field(description="pontos-chave ausentes da resposta")
    unsupported_claims: list[str] = Field(
        description="afirmações da resposta que contradizem a referência ou não estão nela"
    )
    reason: str = Field(description="justificativa em uma frase")


PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Você avalia respostas de um assistente sobre empresas da B3. Compare a RESPOSTA "
            "com a REFERÊNCIA e os PONTOS-CHAVE, escritos por um analista a partir dos "
            "documentos. Não use conhecimento próprio. Diferenças de redação não importam; "
            "números e fatos, sim (arredondamentos razoáveis são aceitos).",
        ),
        (
            "human",
            "PERGUNTA: {question}\n\nREFERÊNCIA: {reference}\n\nPONTOS-CHAVE:\n{key_points}"
            "\n\nRESPOSTA AVALIADA:\n{answer}",
        ),
    ]
)


def judge_provider() -> GeminiProvider:
    s = get_settings()
    if not s.gemini_api_key:
        raise LLMNotConfigured("GEMINI_API_KEY is not set")
    return GeminiProvider(s.eval_judge_model, s.gemini_api_key, s.gemini_timeout_seconds)


def build_judge(provider):
    return PROMPT | provider.structured(JudgeVerdict)


def judge_inputs(question: str, reference: str, key_points: list[str], answer: str) -> dict:
    return {
        "question": question,
        "reference": reference,
        "key_points": "\n".join(f"- {p}" for p in key_points) or "(nenhum)",
        "answer": answer,
    }
