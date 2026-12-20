# Model registry

The existing baseline travels with the engine in ai/engine_v1.json. Its SHA-256 is 50660d889b1bbad96ee6a31e21928bd73452a57c1ec3a849f1b88dd32af95da4.
The optional hybrid pilot is external. Its expected digest lives in ai/versions.py. Set SIGMA_HYBRID_MODEL to its verified local file. An unset variable retains the existing fallback.

Use models/local/ for local artifacts. Save intermediate weights in Drive checkpoints/ and reviewed exports in models/. For each release record model ID, code commit, dataset digest, seed, metrics and file digest. Never point production at a training checkpoint. The legacy training.train command writes the tracked baseline, so run legacy experiments in a disposable checkout.
