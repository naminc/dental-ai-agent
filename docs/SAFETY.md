# Answer safety and limitations

The chatbot generates answers from retrieved dental material and prompt instructions in `src/agent`. The prompt asks it to stay within the available dental context and avoid unsupported diagnosis or medication advice. Model instructions cannot guarantee clinical correctness.

Search may miss relevant passages or return weak matches. `MULTI_QUERY_EXPANSION` can improve recall at the cost of extra model calls. Check returned `sources` and verify clinical claims independently before using an answer for care decisions. This is an information aid, not a clinical decision system.

The Vietnamese [manual question sets](../notebooks/README.md#question-sets) cover dental facts, multi-step questions, unrelated topics, and requests for diagnosis or medication. Their wording remains test input; English notes explain what each set probes. The files do not establish that the model passes every case.
