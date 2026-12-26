# Papers and notes that affect a run record

Checked 26 December 2026 against the sources named below.
These documents are input to the specification. They are not part of the normative text.
A claim below is limited to what the cited source actually reports.

## Reproducibility

Yuan and others, [Understanding and Mitigating Numerical Sources of Nondeterminism in LLM Inference](https://arxiv.org/abs/2506.09501), arXiv:2506.09501.

The paper reports that greedy decoding can still change when evaluation batch size, GPU count, or GPU version changes. Under bfloat16, it reports up to 9 percent accuracy variation and a 9,000 token length difference for DeepSeek-R1-Distill-Qwen-7B across those settings. The stated cause is floating-point non-associativity under limited precision.

What a tape should keep: sampling settings, and the serving stack when it is known, including hardware and numeric precision. One tape is one trial. A single temperature 0 run is not a reproducibility proof.

He, [Defeating Nondeterminism in LLM Inference](https://thinkingmachines.ai/blog/defeating-nondeterminism-in-llm-inference/), Thinking Machines Lab, 10 September 2025.

This is a lab note, not a peer-reviewed paper. It argues that the practical nondeterminism of an inference server comes from a lack of batch invariance: the same request can land in a different batch as server load changes. The note says the forward pass can be deterministic for a fixed batch and still look nondeterministic to a caller.

What a tape should keep: enough identity to compare two runs, and no assumption that temperature 0 makes the outputs identical.

## Agent evaluation

Yao and others, [tau-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains](https://arxiv.org/abs/2406.12045), arXiv:2406.12045.

The paper evaluates tool agents against domain policies and introduces pass^k, the chance that all k trials of a task succeed. It reports that GPT-4o succeeds on under 50 percent of tasks and that retail pass^8 is under 25 percent.

What a tape should keep: the tool calls and outcomes of one trial. A pass^k claim needs the separate tapes of those trials. Runproof does not compute pass^k.

Kapoor and others, [Holistic Agent Leaderboard: The Missing Infrastructure for AI Agent Evaluation](https://arxiv.org/abs/2510.11977), arXiv:2510.11977.

The paper reports 21,730 agent rollouts and about 40,000 dollars of evaluation cost. It finds that accuracy alone misses shortcuts and unsafe actions. Log inspection found agents searching for benchmark answers, and a flight-booking agent using the wrong credit card. It also reports that evaluations rarely publish cost, and that the scaffold changes both accuracy and cost.

What a tape should keep: model calls, tool calls, token usage, and cost for one run. A score without the tool trace cannot show a shortcut.

## Judges and tool risk

Zheng and others, [Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena](https://arxiv.org/abs/2306.05685), arXiv:2306.05685.

The paper measures position bias in pairwise LLM judges. In its swap test, GPT-4 was consistent on 65 percent of cases with the default prompt, and several other judges were lower. The paper's conservative mitigation is to judge both orders and declare a win only when both orders agree.

What a tape should keep: the raw judge output, the parse status, and for a pairwise judgment the order of the candidates.

Ruan and others, [Identifying the Risks of LM Agents with an LM-Emulated Sandbox](https://arxiv.org/abs/2309.15817), arXiv:2309.15817.

ToolEmu uses a language model to emulate tool execution. The paper reports that 68.8 percent of failures found that way were judged valid real-world failures, and that even the safest agent in the study failed 23.9 percent of the time under its evaluator.

What a tape should keep: whether the call could change the outside world. An emulated success is not evidence that the real tool is side-effect free.

## Multi-agent traces

Cemri and others, [Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/abs/2503.13657), arXiv:2503.13657, NeurIPS 2025.

The MAST taxonomy was built from 1,642 traces. Reported modes include step repetition, loss of conversation history, and verification that checks only a superficial condition.

What a tape should keep: events in observation order, the messages actually sent after any compaction, and the raw judge output beside the score.

## What these sources do not justify

- They do not make Runproof a leaderboard, a sandbox, or a judge.
- They do not support a claim that recording a tape makes a model deterministic.
- Percentage figures above belong to the cited studies and their setups. They are not measurements of this repository.
