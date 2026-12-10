"""Explicitly add or update a generated test picture in the authorised folder."""
import argparse
from lab import PICTURES, dummy_png, validate_dummy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='For example dummy-purple.png')
    parser.add_argument('red', type=int)
    parser.add_argument('green', type=int)
    parser.add_argument('blue', type=int)
    args = parser.parse_args()
    if any(not 0 <= x <= 255 for x in (args.red, args.green, args.blue)):
        parser.error('RGB values must be 0 through 255')
    data = dummy_png((args.red, args.green, args.blue))
    validate_dummy(args.name, data)
    PICTURES.mkdir(parents=True, exist_ok=True)
    target = PICTURES / args.name
    if target.is_symlink():
        raise ValueError('Symbolic links are forbidden')
    temporary = target.with_suffix('.new')
    if temporary.is_symlink():
        raise ValueError('Symbolic links are forbidden')
    temporary.write_bytes(data)
    temporary.replace(target)
    print('Created/updated dummy picture:', target)


if __name__ == '__main__':
    main()
