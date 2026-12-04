# Simulados

Bancos de questões de múltipla escolha para estudar os temas de certificações de AWS e Datadog. São bilíngues (português e inglês) e vêm com gabarito e explicação.

| Simulado | Questões | Alternativas | Domínios | Arquivos |
| --- | --- | --- | --- | --- |
| AWS Certified Cloud Practitioner (CLF-C02) | 65 (8 com duas respostas) | A–E | 4 | [`aws/cloud-practitioner.json`](aws/cloud-practitioner.json), [`aws/cloud-practitioner-flashcards.csv`](aws/cloud-practitioner-flashcards.csv) |
| Datadog Fundamentals | 90 | A–C | 6 | [`datadog/fundamentals.json`](datadog/fundamentals.json), [`datadog/fundamentals-flashcards.csv`](datadog/fundamentals-flashcards.csv) |
| Datadog APM & Distributed Tracing | 90 | A–D | 5 | [`datadog/apm.json`](datadog/apm.json), [`datadog/apm-flashcards.csv`](datadog/apm-flashcards.csv) |

> **Autoria:** material original de estudo, escrito pelo autor deste repositório a partir da documentação pública da AWS e da Datadog. Não é prova oficial, não reproduz questões dos exames de certificação e não tem afiliação com a Amazon Web Services, Inc. nem com a Datadog, Inc. "AWS" e "Datadog" são marcas registradas dos respectivos donos. A fonte publicada destes dados é o repositório [araujoajoao/studylab](https://github.com/araujoajoao/studylab).

## Nos apps

Os três apps têm um modo simulado com estas questões: a CLI (`F7` ou o comando `simulado`), o app Expo e o app SwiftUI (aba **Simulados**). Cada app embarca uma cópia destes arquivos. Depois de editar algum JSON daqui, rode `make simulados` para atualizar as cópias; o teste de integridade falha enquanto elas estiverem diferentes.

## Formato JSON

Cada arquivo é uma lista de questões com estes campos:

| Campo | Tipo | Descrição |
| --- | --- | --- |
| `id` | int | Número da questão, a partir de 1, sem repetição |
| `part_id` | int | Número do domínio |
| `part_en` / `part_pt` | string | Nome do domínio |
| `question_en` / `question_pt` | string | Enunciado |
| `options_en` / `options_pt` | objeto | Alternativas (`"A"`, `"B"`, …), com as mesmas chaves nos dois idiomas |
| `correct` | string ou lista | Letra da alternativa correta; nas questões com mais de uma resposta, lista de letras (`["A", "C"]`) |
| `explanation_en` / `explanation_pt` | string | Justificativa técnica |
| `tags` | lista de strings | Assuntos da questão (no AWS, em português) |
| `is_multiple` | bool | Só no AWS: `true` quando a questão tem mais de uma resposta |
| `tags_en` | lista de strings | Só no AWS: assuntos em inglês |

```json
{
  "id": 1,
  "part_id": 1,
  "part_pt": "Parte 1: Sistemas, Redes e Fundamentos de Observabilidade",
  "question_pt": "No gerenciamento de memória do sistema operacional, o espaço de swap é utilizado para:",
  "options_pt": { "A": "…", "B": "…", "C": "…" },
  "correct": "A",
  "explanation_pt": "…",
  "tags": ["Sistema Operacional", "Memória", "Swap"]
}
```

## Flashcards CSV

Os arquivos `*-flashcards.csv` têm as colunas `Front`, `Back` e `Tags`, com uma questão por linha. Os campos usam HTML simples para formatação. Apps de flashcards que importam CSV com HTML leem esses arquivos diretamente.

## Integridade

O teste [`tests/test_practice_exams.py`](../../tests/test_practice_exams.py) confere o esquema, os ids, o gabarito (inclusive nas questões com duas respostas) e as duplicatas. Ele também verifica se o JSON e o CSV têm o mesmo número de questões e se as cópias dos apps estão iguais a estes arquivos.
