import asyncio
import sys

from src.radio_liquid.pipeline import run_pipeline


def main():
    station_path = sys.argv[1] if len(sys.argv) > 1 else "stations/8bit_coffeehouse.yaml"
    queue_dir = sys.argv[2] if len(sys.argv) > 2 else None
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 5

    print(f"Station: {station_path}")
    print(f"Count:   {count}")
    print()

    files = asyncio.run(run_pipeline(station_path, queue_dir, count))

    print(f"\nDone! Generated {len(files)} files:")
    for f in files:
        print(f"  {f}")


if __name__ == "__main__":
    main()
