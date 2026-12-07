import argparse
import json

from . import ExamError, check_exam, generate_exam


def main():
    parser = argparse.ArgumentParser(prog="gosa", description="Typeset a one- or two-column A4 exam paper with GOSA.")
    parser.add_argument("metadata", help="UTF-8 exam metadata JSON")
    parser.add_argument("bank", help="UTF-8 question bank JSONL")
    parser.add_argument("--style", metavar="FILE", help="optional JSON stylesheet")
    parser.add_argument("--figures", metavar="DIR", help="folder containing question images")
    parser.add_argument("-o", "--output", help="PDF file or output directory for PNGs or a bundle")
    parser.add_argument("--document", choices=("exam", "answer-key", "answer-sheet", "bundle"), default="exam")
    parser.add_argument("--check", action="store_true", help="print the selection and score summary")
    parser.add_argument("--total-points", type=int, help="require this exact selected point total")
    parser.add_argument("--format", choices=("pdf", "png"), default="pdf", help="default: pdf")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--all", action="store_true", help="use the entire bank (default)")
    mode.add_argument("--blueprint", metavar="FILE", help="JSON selection quotas and optional expected score")
    mode.add_argument("--range", dest="question_range", metavar="N-M,...",
                      help="one-based inclusive positions, e.g. 1-3,7")
    mode.add_argument("--random", type=int, dest="random_count", metavar="N",
                      help="draw N distinct questions in random order")
    parser.add_argument("--seed", type=int, help="reproduce a random selection")
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument("--forms", type=int, metavar="N", help="write forms A onward and their order manifests")
    variants.add_argument("--manifest", help="reprint a recorded form using its manifest")
    parser.add_argument("--keep-question-order", action="store_true", help="keep questions in selection order across forms")
    parser.add_argument("--keep-choice-order", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--dpi", type=int, default=180, help="PNG pixels per inch (default: 180)")
    args = parser.parse_args()
    options = dict(style_path=args.style, figures_dir=args.figures, question_range=args.question_range,
                   random_count=args.random_count, seed=args.seed, blueprint_path=args.blueprint,
                   total_points=args.total_points)
    try:
        if args.check:
            if args.forms is not None:
                parser.error("--check checks selection; omit --forms")
            report = check_exam(args.metadata, args.bank, manifest_path=args.manifest, **options)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return
        if args.output is None:
            parser.error("--output is required to write documents")
        paths = generate_exam(
            args.metadata, args.bank, args.output, format=args.format,
            document=args.document, dpi=args.dpi, forms=args.forms, manifest_path=args.manifest,
            shuffle_questions=not args.keep_question_order, **options,
        )
    except (ExamError, OSError, UnicodeError) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()
