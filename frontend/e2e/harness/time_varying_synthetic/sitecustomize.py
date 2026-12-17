"""Opt-in E2E harness hook: give synthetic experiments a time-varying dataset.

The stock synthetic generator repeats one map every day, so every trend is zero.
``full_chain.spec.ts`` starts its own backend with this directory and the repository
root on ``PYTHONPATH``. Python then imports this module in the server and in every
experiment and replay worker it spawns, before ``oceanx`` binds the generator.

Nothing else puts this directory on ``PYTHONPATH``, so the shared E2E backend and
the application keep the stock generator.
"""

import os

if os.environ.get("OCEANX_E2E_SYNTHETIC_PROFILE") == "trend_annual":
    if os.environ.get("OCEANX_ENFORCE_TEST_ISOLATION") != "1":
        raise RuntimeError("The time-varying E2E profile requires OCEANX_ENFORCE_TEST_ISOLATION=1.")

    from oceanx.benchmarks import synthetic_oisst
    from tests.fixtures.synthetic_datasets import create_synthetic_trend_annual_oisst_dataset

    synthetic_oisst.create_synthetic_oisst_dataset = create_synthetic_trend_annual_oisst_dataset
