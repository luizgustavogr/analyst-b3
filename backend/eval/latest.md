# Evaluation run 20261203-133936

30 questions · layers: interpretation, retrieval, generation · judge: gemini-3.5-flash-lite · LLM calls: 43

**Self-judged:** the judge is the answering model itself; open-text scores may be inflated (self-preference bias).

| Metric | Value | vs. baseline (20261203-131234) |
| --- | --- | --- |
| Interpretation: company | 1.00 | = |
| Interpretation: period | 1.00 | +0.07 ▲ |
| Interpretation: metrics | 0.90 | = |
| Retrieval: hit@3 | 0.75 | = |
| Retrieval: hit@k (passages sent to the LLM) | 0.92 | = |
| Retrieval: MRR | 0.64 | = |
| Answers: overall score | 0.92 | +0.08 ▲ |
| Answers: answerable questions | 0.90 | +0.10 ▲ |
| Answers: correct refusals | 1.00 | = |
| Answers: false refusals | 0.08 | -0.04 ▲ |
| Answers: right citation | 1.00 | +0.05 ▲ |
| Answers: grounded | 1.00 | = |
| Answers: judge score (open text) | 0.93 | +0.07 ▲ |

## Failures (5)

- **f01-petr-lucro-4t25** (Qual foi o lucro líquido da Petrobras no 4T25?): no passage with the answer among those sent to the LLM
  - answer: No 4T25, o lucro líquido atribuído aos acionistas da controladora da Petrobras foi de R$ 15,56 bilhões (valor calculado) e o lucro líquido consolidado totalizou R$ 15,65 bilhões (valor calculado).
- **f02-petr-divida-3t26** (Quanto a Petrobras devia em empréstimos e financiamentos ao fim do 3T26?): interpretation got ticker=PETR3 period=3T26 metrics=[]; refused an answerable question; missing numbers ['362,51|362,5']
  - answer: Não encontrei essa informação nos documentos disponíveis. Os documentos mencionam que a Petrobras liquidou empréstimos e financiamentos no montante de R$ 10,6 bilhões e realizou captações de R$ 6 bilhões no 3T26, mas não informam o saldo total da dívida ao fim do período.
- **f08-weg-lucrou-3t26** (Quanto a WEG lucrou no 3T26?): interpretation got ticker=WEGE3 period=3T26 metrics=[]
  - answer: De acordo com o release de resultados da WEG referente ao 3T26, o lucro líquido (lucro líquido do exercício) no período foi de R$ 1.665,2 milhões (ou R$ 1.665.222 mil), representando um aumento de 0,9% em relação ao 3T25 e de 6,8% em relação ao 2T26.
- **p03-abev-ebitda-1q26** (EBITDA ajustado da Ambev no 1Q26): judge: partial (A resposta traz o crescimento orgânico correto, mas inclui informações financeiras ausentes na referência e omite a margem EBITDA ajustada.; missing: ['margem de 33,6%']; unsupported: ['No primeiro trimestre de 2026 (1T26), o EBITDA ajustado consolidado da Ambev foi de R$ 7.555,0 milhões', 'representando um crescimento reportado de 1,5%'])
  - answer: No primeiro trimestre de 2026 (1T26), o EBITDA ajustado consolidado da Ambev foi de R$ 7.555,0 milhões, representando um crescimento reportado de 1,5% e um crescimento orgânico de 10,1% em comparação ao 1T25.
- **k02-comparacao-2025** (Quem lucrou mais em 2025, Petrobras ou Vale?): interpretation got ticker=None period=2025 metrics=[]; refused an answerable question
  - answer: Não encontrei essa informação nos documentos disponíveis. Os documentos apresentam dados de lucro líquido para a Petrobras em 2025, mas não contêm informações sobre o lucro da Vale para o mesmo período.

## Reading this run

- **Tuned on this set.** Changes since the baseline were chosen from the baseline's
  failures and measured on the same 30 questions: (B) months and relative years in the
  question rules, (C) comparisons searched company by company. The gain shows the fixes
  work on these questions, not how much they generalize.
- **Judge noise.** The open-text score moved +0.07, but at least one verdict changed with
  nothing in the system changing for that question (t03, partial -> correct): the answer's
  wording varied and so did the self-judge. With 8 judged questions each flipped verdict
  moves the average by ~0.06; treat the judge delta as noise.
- **Still failing:** f02 and f08 (verbs "devia"/"lucrou" not recognized as metrics), k02
  (comparison: Vale's passages didn't carry its profit and, without the metric, no CVM
  facts), p03 (reference omits figures that are in the document), f01 (answered right via
  the CVM fact; the table passage wasn't retrieved).
