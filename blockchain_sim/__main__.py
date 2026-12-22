import argparse
import json

from .simulator import BlockchainSimulation


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Simulate a BAV-9 hash-linked ledger and online classifier."
    )
    parser.add_argument(
        "magnitudes",
        nargs="+",
        help="one or more exact 80-digit decimal magnitudes",
    )
    args = parser.parse_args()

    simulation = BlockchainSimulation()
    try:
        for magnitude in args.magnitudes:
            simulation.launch(magnitude)
    except ValueError as error:
        parser.error(str(error))

    print(
        json.dumps(
            {
                "simulation_only": True,
                "chain_valid": simulation.validate_chain(),
                "blocks": [block.as_dict() for block in simulation.blocks],
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
