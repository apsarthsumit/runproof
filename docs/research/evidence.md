# Evidence dossier

Collected 26 December 2026 from public GitHub issues and repository metadata.
This dossier is the problem statement behind the Runproof specification.
Comment counts are a weak signal. Several loud threads are product pitches.
The claims below come from issue bodies and replies that described a reproducible failure.

## What was searched

Open issues, sorted by comments or reactions, in:

- langchain-ai/langchain
- langchain-ai/langgraph
- crewAIInc/crewAI
- vllm-project/vllm
- ggml-org/llama.cpp
- ollama/ollama
- BerriAI/litellm
- langgenius/dify
- langfuse/langfuse
- huggingface/transformers
- huggingface/datasets
- pytorch/pytorch
- run-llama/llama_index
- open-webui/open-webui
- unslothai/unsloth
- microsoft/autogen
- mlflow/mlflow
- confident-ai/deepeval
- vibrantlabsai/ragas
- promptfoo/promptfoo
- OpenHands/OpenHands

A global GitHub search for phrases such as "LLM evaluation" was discarded as a ranking source.
It returned threads with 2,500 comments that are machine work queues, not human bug reports.

## Failures that a run record must be able to show

| Failure | Source | What the record must capture |
| --- | --- | --- |
| The issue reports that five byte-identical temperature 0 requests returned different completions only when the prompt was above `indexer_budget`. One table row showed 4 distinct completions out of 5 | [vLLM #54521](https://github.com/vllm-project/vllm/issues/54521) | Model, server build, sampling settings, prompt bytes, and each output |
| Speculative decoding changed greedy output when the target was quantized | [llama.cpp #25618](https://github.com/ggml-org/llama.cpp/issues/25618) | Decoding mode and quantization of the served model |
| Batch-dependent nondeterminism is still an open vLLM work item | [vLLM #27433](https://github.com/vllm-project/vllm/issues/27433) | Enough identity to compare two runs of the same request |
| An MCP tool call timed out and was sent again, up to three times | [CrewAI #8932](https://github.com/crewAIInc/crewAI/issues/8932) | Whether the call was sent, and a status of unknown after timeout |
| A local tool could still run twice after a raised error | [CrewAI #9341](https://github.com/crewAIInc/crewAI/issues/9341), [#9799](https://github.com/crewAIInc/crewAI/issues/9799) | Each attempt as its own event, tied to one action id |
| A long tool call was re-dispatched from a checkpoint while the original was still running | [LangGraph #7417](https://github.com/langchain-ai/langgraph/issues/7417) | Start, in-flight, and duplicate attempts for one logical action |
| A feature request asks to bind human approval to the exact tool call the reviewer saw | [LangChain #42463](https://github.com/langchain-ai/langchain/issues/42463) | The reviewed tool name and canonical arguments |
| Structured output failed the schema the application declared | [LangChain #36603](https://github.com/langchain-ai/langchain/issues/36603) | Raw model text and the parser error |
| The server returned "no user query found". One comment suggested pruning. A later reproduction used a tool-loop transcript that contained no user message | [Ollama #17778](https://github.com/ollama/ollama/issues/17778) | The exact messages sent to the model |
| Tool-call parse failures returned HTTP 500 | [llama.cpp #20650](https://github.com/ggml-org/llama.cpp/issues/20650) | Raw tool-call text and the parse error |
| A gateway auto-executed the client's own tools and broke the agent | [LiteLLM #37031](https://github.com/BerriAI/litellm/issues/37031) | Who was supposed to execute each tool call |
| Keyword search returned no hits while the matching chunk existed | [Dify #40680](https://github.com/langgenius/dify/issues/40680) | Retrieval query, hit count, and an empty-result flag |
| Agent context compaction dropped prefix-cache hits from about 99% to 10.1% | [Dify #44826](https://github.com/langgenius/dify/issues/44826) | Cache read tokens, and the prompt before and after compaction |
| The tracing table showed $0.00 on the root span. The trace total was visible only after opening the trace | [Langfuse #16077](https://github.com/langfuse/langfuse/issues/16077) | Cost on each model call, plus a conversation total |
| Cached input tokens were counted twice | [Langfuse #10592](https://github.com/langfuse/langfuse/issues/10592) | Separate cache-read and cache-write token fields |
| A faithfulness metric failed to parse, sometimes, on the same input | [Ragas #1150](https://github.com/vibrantlabsai/ragas/issues/1150) | The judge model's raw output, separate from the score |
| An evaluation model returned invalid JSON | [DeepEval #929](https://github.com/confident-ai/deepeval/issues/929) | Judge input, judge output, and parse failure |
| Paid cloud inference succeeded 1 time in 20 while the local server looked healthy | [Ollama #15453](https://github.com/ollama/ollama/issues/15453) | Provider, endpoint, and the transport outcome of each call |
| A newly released model would not start on A100/A800 | [vLLM #50576](https://github.com/vllm-project/vllm/issues/50576) | Hardware and server build on the run |
| An RFC says reviewers often receive eval numbers as screenshots or hand-run output, which are hard to reproduce | [vLLM #61698](https://github.com/vllm-project/vllm/issues/61698) | A portable record another machine can re-run |

## Adjacent categories that are already occupied

Local runtimes, agent frameworks, trace platforms, and evaluation runners already exist. Runproof does not replace those products. It defines the portable record they, and a plain script, can emit and check.

Research notes that affect what a tape should keep are in [papers.md](papers.md).

## Reading limits

GitHub over-represents builders who file issues. It under-represents researchers who never open a ticket. Star counts show attention, not fitness. This dossier is input to a specification. It is not a market survey.
