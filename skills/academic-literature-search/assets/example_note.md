---
title: "Conservative Q-Learning for Offline Reinforcement Learning"
authors: ["Aviral Kumar", "Aurick Zhou", "George Tucker", "Sergey Levine"]
year: 2020
venue: "NeurIPS"
doi: "10.5555/3495724.3496817"
arxiv: "2006.04779"
url: "https://www.semanticscholar.org/paper/abc"
pdf: "https://arxiv.org/pdf/2006.04779"
citations: 2531
sources: ["arxiv", "semantic_scholar", "dblp"]
fields: ["Computer Science", "Reinforcement Learning"]
tags: ["paper", "computer-science", "reinforcement-learning"]
key: kumar-2020-conservative-q-learning-for-offline-reinforcement-learning
dedup_id: doi:10.5555/3495724.3496817
created: 2026-06-05T02:38:45.254430+00:00
relevance_score: 0.74
---

# Conservative Q-Learning for Offline Reinforcement Learning

**Authors:** [[Aviral Kumar]], [[Aurick Zhou]], [[George Tucker]], [[Sergey Levine]]

## Bibliometrics
- **Venue:** [[NeurIPS]] ([[2020]])
- **Citations:** 2531 (influential: 412)
- **Sources:** arxiv, semantic_scholar, dblp
- **DOI:** [10.5555/3495724.3496817](https://doi.org/10.5555/3495724.3496817)
- **arXiv:** [2006.04779](https://arxiv.org/abs/2006.04779)
- **PDF:** [link](https://arxiv.org/pdf/2006.04779)
- **Ranking signals:** relevance=0.91 (semantic), importance=0.85, freshness=0.18 → **0.74**

## Abstract
Effectively leveraging large, previously collected datasets in reinforcement learning (RL) is a key challenge for large-scale real-world applications. Offline RL algorithms promise to learn effective policies from such datasets without further interaction. We propose conservative Q-learning (CQL), which aims to address value overestimation by learning a conservative Q-function.

## Summary
Offline RL suffers from value overestimation on out-of-distribution actions. CQL learns a Q-function that lower-bounds the true value, yielding a conservative estimate that prevents the policy from exploiting overestimated actions.

## Methodology
Adds a regularizer that minimizes Q-values under a learned policy distribution while maximizing them under the dataset distribution, on top of standard Bellman error. Implemented over SAC/DQN backbones.

## Key Contributions
- A theoretically-grounded lower bound on policy value
- A simple regularizer addable to existing actor-critic / Q-learning methods
- Strong empirical results on D4RL and Atari offline benchmarks

## Strengths
- Minimal implementation overhead over SAC/DQN
- Theoretical guarantees on value underestimation
- Robust across diverse offline datasets

## Weaknesses / Limitations
- Can be overly conservative on narrow datasets
- Sensitive to the conservatism coefficient alpha

## Relevance to My Research
Foundational baseline for any offline-RL related-work section; the conservatism principle is a recurring motif competing approaches react to.

## Related Papers
- [[Off-Policy Deep RL without Exploration (BCQ)]] — ICML 2019
- [[Behavior Regularized Offline RL]] — arXiv 2019

## Personal Notes
> [!todo] Your own notes go here.
