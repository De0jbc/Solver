"""Generate solver-ready demand stress scenarios without changing demo data."""
from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path

from generate_data import generate

FACTORS = (1, 2, 5, 10)


def build(output_dir: Path, seed: int = 20261130, periods: int = 4) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    baseline = generate(seed=seed, periods=periods)
    scenarios = []

    for factor in FACTORS:
        scenario = deepcopy(baseline)
        scenario['metadata'] = {
            **scenario['metadata'],
            'name': f'Synthetic Europe demand stress {factor}x',
            'demand_multiplier': factor,
            'dataset_type': 'solver-ready synthetic demand stress test',
        }
        for market in scenario['demand'].values():
            for sku, values in market.items():
                market[sku] = [value * factor for value in values]

        filename = 'baseline.json' if factor == 1 else f'demand_{factor}x.json'
        (output_dir / filename).write_text(
            json.dumps(scenario, indent=2, ensure_ascii=False),
            encoding='utf-8',
        )
        scenarios.append({'demand_multiplier': factor, 'file': filename})

    manifest = {
        'seed': seed,
        'periods': periods,
        'source': 'fully synthetic assumptions; no operational or company data',
        'dataset_type': 'solver-ready demand stress tests',
        'solver_input': 'compact JSON scenario format',
        'supply_changed': False,
        'scenarios': scenarios,
    }
    (output_dir / 'manifest.json').write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding='utf-8',
    )
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--out',
        type=Path,
        default=Path(__file__).resolve().parent.parent / 'data' / 'stress_test_scenarios',
    )
    parser.add_argument('--seed', type=int, default=20261130)
    parser.add_argument('--periods', type=int, default=4)
    args = parser.parse_args()
    print(json.dumps(build(args.out, args.seed, args.periods), indent=2))
