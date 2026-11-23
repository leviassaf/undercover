"""The UnderCover Agent's command line."""

import argparse
import logging

from dotenv import load_dotenv

from agent import api, harness, llm


def positive(text: str) -> int:
    """Read a whole number above zero, for argparse."""
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def main(argv: list[str] | None = None) -> None:
    """Work the named claims one by one, or run the queue agent on the queue."""
    parser = argparse.ArgumentParser(description="Run the UnderCover Agent.")
    parser.add_argument("claim_ids", nargs="*", help="claims to work, no queue agent")
    parser.add_argument(
        "--cap",
        type=positive,
        help="most claims to work in a run, default all waiting",
    )
    args = parser.parse_args(argv)
    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    if args.claim_ids:
        for claim_id in args.claim_ids:
            print(harness.work_claim(claim_id, None, llm.model))
        return
    cap = args.cap or len(api.waiting_claims())
    if cap < 1:
        print("No claims are waiting.")
        return
    print(harness.run_queue(cap, llm.model(), llm.model))


if __name__ == "__main__":
    main()
