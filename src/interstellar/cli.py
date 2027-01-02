import json
from typing import Annotated, Any

import typer
from shamir_mnemonic import MnemonicError
from shamir_mnemonic.constants import MAX_SHARE_COUNT
from typer.core import TyperGroup

from interstellar import __version__
from interstellar.prompt import read_line
from interstellar.tools import BIP39, SLIP39


class CLI:
    """Command Line Interface for BIP39 mnemonic generation and validation."""

    def __init__(self) -> None:
        """Initialize CLI with BIP39 and SLIP39 handlers."""
        self.bip39 = BIP39()
        self.slip39 = SLIP39()

    def get_mnemos(self, filename: str) -> list[list[str]]:
        """Read mnemonics from a file.

        Args:
            filename: Path to file containing mnemonics.

        Returns:
            2D list of mnemonic parts, one row per line, skipping blank lines.

        Raises:
            typer.BadParameter: If the file is missing or is not UTF-8 text.
        """
        try:
            with open(filename, encoding="utf-8-sig") as f:
                lines = f.readlines()
        # Without the name: it can be a mnemonic that belongs to --mnemonic
        except FileNotFoundError:
            raise typer.BadParameter(
                "File not found. Check the value of --filename."
            ) from None
        except (OSError, UnicodeDecodeError):
            raise typer.BadParameter(
                "Cannot read a UTF-8 text file. Check the value of --filename."
            ) from None
        return [
            [subline.strip() for subline in line.strip().split(",")]
            for line in lines
            if line.strip()
        ]

    def normalize(self, mnemonic: str) -> str:
        """Collapse whitespace and lowercase a mnemonic.

        BIP39 validation splits on single spaces and matches lowercase words.

        Args:
            mnemonic: Mnemonic as typed or read from a file.

        Returns:
            The mnemonic's words in lowercase, separated by single spaces.
        """
        return " ".join(mnemonic.split()).lower()

    def enforce_standard(self, standard: str) -> None:
        """Validate that standard is either 'BIP39' or 'SLIP39'.

        Args:
            standard: The standard to validate.

        Raises:
            typer.BadParameter: If standard is not 'BIP39' or 'SLIP39'.
        """
        if standard.upper() not in ["SLIP39", "BIP39"]:
            raise typer.BadParameter("Standard must be either 'SLIP39' or 'BIP39'")

    def parse_2D_list(self, value: str) -> list[list[str]]:
        """Parse a string representation of a 2D list.

        Args:
            value: Semicolon-separated rows, comma-separated columns.

        Returns:
            2D list of strings.
        """
        value = value.strip()
        if not value:
            return []
        lines = value.split(";")
        result = [line.strip().split(",") for line in lines]
        return result


class _Commands(TyperGroup):
    """The commands, with an error for an unknown one that does not repeat it."""

    def resolve_command(self, ctx: Any, args: list[str]) -> Any:
        """Find the command that the first argument names.

        Typer's own error prints the argument, and it can be a mnemonic or a
        share that was given without a command.

        Args:
            ctx: Context of the call.
            args: The arguments from the command's name on.

        Returns:
            The command's name, the command, and the arguments after it.
        """
        # Shell completion also resolves names that do not exist
        if (
            not ctx.resilient_parsing
            and not args[0].startswith("-")
            and self.get_command(ctx, args[0]) is None
        ):
            ctx.fail(f"No such command. The commands are: {', '.join(self.commands)}.")
        return super().resolve_command(ctx, args)


# Typer's tracebacks print each frame's local variables by default, and
# here those hold the mnemonic, its entropy, and the shares.
app = typer.Typer(
    cls=_Commands,
    pretty_exceptions_show_locals=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)
cli = CLI()
version_help = "Show the installed version."


def _convert_digits_to_words(digit_string: str, standard: str, place: str) -> str:
    """Convert space-separated 1-indexed digits to words.

    Args:
        digit_string: Space-separated digit indices (1-indexed).
        standard: Standard name for error messages ('BIP39' or 'SLIP39').
        place: Which share or part this is, for error messages.

    Returns:
        Space-separated words.

    Raises:
        typer.BadParameter: If any index is out of valid range.
    """
    wordlist = cli.slip39.words if standard.upper() == "SLIP39" else cli.bip39.words
    by_index = {str(index): word for index, word in enumerate(wordlist, start=1)}
    words = []
    for position, index in enumerate(digit_string.split(), start=1):
        word = by_index.get(index.lstrip("0"))
        if word is None:
            # Not the index itself: a mistyped one is close to a secret one
            raise typer.BadParameter(
                f"Invalid {standard} digit at {place}, word {position}. "
                f"Must be an integer from 1 to {len(wordlist)}."
            )
        words.append(word)
    return " ".join(words)


def _refuse_extra_args(ctx: typer.Context) -> None:
    """Refuse words that belong to no option, and do not repeat them.

    Without this, Click's own error prints them all, and they are the rest of
    a mnemonic or share that was given without quotes.

    Args:
        ctx: Context of a command that lets extra arguments through.

    Raises:
        typer.BadParameter: If there are such words.
    """
    if ctx.args:
        raise typer.BadParameter(
            "Put quotes around the whole value of --mnemonic or --shares, or leave "
            "the option out to type the value at a hidden prompt. "
            "The command takes no words outside its options."
        )


def _ask(text: str) -> str:
    """Ask at a hidden prompt until there is an answer.

    Args:
        text: What to ask for.

    Returns:
        The answer, which is one line.

    Raises:
        typer.Abort: If the prompt is closed.
        typer.BadParameter: If the answer has more than one line.
    """
    answer = ""
    while not answer:
        typer.echo(f"{text}: ", err=True, nl=False)
        try:
            answer = read_line()
        except (EOFError, KeyboardInterrupt):
            raise typer.Abort() from None
        except ValueError:
            raise typer.BadParameter(
                "The prompt takes one line, and this input had more. Nothing was "
                "used. Put it all on one line and paste it again."
            ) from None
        finally:
            typer.echo(err=True)
    return answer


@app.callback()
def main(
    show_version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-v",
            help=version_help,
            callback=lambda value: version() if value else None,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """CLI for managing cryptocurrency mnemonics using BIP39 and SLIP39 standards."""


@app.command(
    help="Split a BIP39 mnemonic into parts or SLIP39 shares for secure backup.",
    context_settings={"allow_extra_args": True},
)
def deconstruct(
    ctx: typer.Context,
    mnemonic: Annotated[
        str,
        typer.Option(
            "--mnemonic",
            "-m",
            help="BIP39 mnemonic to deconstruct, kept in shell history. Without "
            "this or --filename, a prompt asks for it with hidden input",
        ),
    ] = "",
    filename: Annotated[
        str,
        typer.Option(
            "--filename", "-f", help="File holding the BIP39 mnemonic on one line"
        ),
    ] = "",
    standard: Annotated[
        str, typer.Option("--standard", "-s", help="Output format: 'BIP39' or 'SLIP39'")
    ] = "SLIP39",
    required: Annotated[
        int,
        typer.Option(
            "--required",
            "-r",
            help="SLIP39 shares needed from each group (the 2 in 2-of-3)",
        ),
    ] = 2,
    total: Annotated[
        int,
        typer.Option(
            "--total",
            "-t",
            help="SLIP39 shares to make for each group (the 3 in 2-of-3)",
        ),
    ] = 3,
    digits: Annotated[
        bool,
        typer.Option(
            "--digits", "-d", help="Output format: use digits instead of words"
        ),
    ] = False,
) -> None:
    """Split a BIP39 mnemonic into parts or SLIP39 shares."""
    _refuse_extra_args(ctx)
    cli.enforce_standard(standard)
    if standard.upper() == "SLIP39" and not (
        required == total == 1 or 2 <= required <= total <= MAX_SHARE_COUNT
    ):
        raise typer.BadParameter(
            "--required and --total must be 1 of 1, or M of N with "
            f"2 <= M <= N <= {MAX_SHARE_COUNT}"
        )
    if mnemonic and filename:
        raise typer.BadParameter("Give only one of --mnemonic and --filename")
    if filename:
        mnemos = [part for row in cli.get_mnemos(filename) for part in row]
        # Part of a longer mnemonic can be a valid mnemonic of another wallet,
        # so refuse the file over guessing which of its words belong together
        if len(mnemos) > 1:
            raise typer.BadParameter(
                "The file must hold one mnemonic, with all its words on one line, "
                "no commas, and no other text. Check the value of --filename."
            )
        mnemonic = "".join(mnemos)
    elif not mnemonic:
        mnemonic = _ask("BIP39 mnemonic")
        # Hidden input gives no other sign that a part of it is missing
        typer.echo(f"Read {len(mnemonic.split())} words", err=True)
    mnemonic = cli.normalize(mnemonic)
    if not mnemonic:
        raise typer.BadParameter("Mnemonic is required")

    # Auto-detect split based on mnemonic length
    word_count = len(mnemonic.split())
    split = 2 if word_count == 24 else 1

    try:
        bip_parts = cli.bip39.deconstruct(mnemonic, split)
    except ValueError:
        raise typer.BadParameter("Invalid BIP39 mnemonic") from None
    if standard.upper() == "BIP39":
        output = []
        for bip_part in bip_parts:
            mnemonic_output = bip_part
            if digits:
                # Convert words to 1-indexed digits
                mnemonic_output = " ".join(
                    str(cli.bip39.map[word]) for word in bip_part.split()
                )
            output.append(
                {
                    "standard": "BIP39",
                    "mnemonic": mnemonic_output,
                    "eth_addr": cli.bip39.eth(bip_part),
                    "digits": digits,
                }
            )
        typer.echo(json.dumps(output))
        # Apart from the parts, so that a part does not say which wallet it opens
        typer.echo(
            f"Address for reconstruct --address: {cli.bip39.eth(mnemonic)}", err=True
        )
    else:
        total_shares: list[list[str]] = []
        for part in bip_parts:
            shares = cli.slip39.deconstruct(part, required, total)
            if digits:
                shares = [
                    " ".join(str(cli.slip39.map[word]) for word in share.split())
                    for share in shares
                ]
            total_shares.append(shares)

        output = {
            "standard": "SLIP39",
            "shares": total_shares,
            # The full mnemonic's address, for reconstruct --address
            "eth_addr": cli.bip39.eth(mnemonic),
            "split": split,
            "digits": digits,
        }
        typer.echo(json.dumps(output))


@app.command(
    help="Reconstruct a BIP39 mnemonic from SLIP39 shares or BIP39 parts.",
    context_settings={"allow_extra_args": True},
)
def reconstruct(
    ctx: typer.Context,
    shares: Annotated[
        str,
        typer.Option(
            "--shares",
            "-x",
            help="SLIP39 shares or BIP39 parts to reconstruct, with commas between "
            "shares and semicolons between groups, kept in shell history. Without "
            "this or --filename, a prompt asks for them with hidden input",
        ),
    ] = "",
    filename: Annotated[
        str,
        typer.Option(
            "--filename",
            "-f",
            help="File containing the shares, one group per line with commas "
            "between shares",
        ),
    ] = "",
    standard: Annotated[
        str, typer.Option("--standard", "-s", help="Input format: 'BIP39' or 'SLIP39'")
    ] = "SLIP39",
    digits: Annotated[
        bool,
        typer.Option(
            "--digits", "-d", help="Input format: use digits instead of words"
        ),
    ] = False,
    address: Annotated[
        str,
        typer.Option(
            "--address",
            "-a",
            help="The full mnemonic's address, which deconstruct prints. Fails if "
            "the recovered mnemonic derives a different address, as it does when "
            "groups or parts are out of order",
        ),
    ] = "",
) -> None:
    """Reconstruct a BIP39 mnemonic from SLIP39 shares or BIP39 parts."""
    _refuse_extra_args(ctx)
    cli.enforce_standard(standard)
    if shares and filename:
        raise typer.BadParameter("Give only one of --shares and --filename")
    share_groups = cli.parse_2D_list(shares)
    if filename:
        share_groups = cli.get_mnemos(filename)
    elif not share_groups:
        share_groups = cli.parse_2D_list(
            _ask("Shares (commas between shares, semicolons between groups)")
        )
    if not share_groups:
        raise typer.BadParameter("Shares are required")

    required = 0
    reconstructed_parts: list[str] = []

    if standard.upper() == "SLIP39":
        for gidx, group in enumerate(share_groups):
            if digits:
                group = [
                    _convert_digits_to_words(
                        member, "SLIP39", f"group {gidx + 1}, share {midx + 1}"
                    )
                    for midx, member in enumerate(group)
                ]

            required = 0
            try:
                required = cli.slip39.get_required(group[0])
                reconstructed_parts.append(cli.slip39.reconstruct(group))
            except MnemonicError:
                needed = f"this group needs {required}" if required else "2 for 2-of-3"
                raise typer.BadParameter(
                    f"The shares in group {gidx + 1} do not recover a secret: "
                    "check each word, and give exactly the required number of "
                    f"different shares ({needed})"
                ) from None
            except ValueError:
                raise typer.BadParameter(
                    f"The secret in group {gidx + 1} is not the size of a BIP39 "
                    "mnemonic, so it cannot become one"
                ) from None
    else:  # BIP39
        reconstructed_parts = [
            cli.normalize(part) for group in share_groups for part in group
        ]
        if digits:
            # Convert 1-indexed digits back to words
            reconstructed_parts = [
                _convert_digits_to_words(part, "BIP39", f"part {pidx + 1}")
                for pidx, part in enumerate(reconstructed_parts)
            ]
    try:
        reconstructed = cli.bip39.reconstruct(reconstructed_parts)
    except (ValueError, LookupError):
        raise typer.BadParameter(
            "The parts do not form a BIP39 mnemonic: "
            "check each word and the number of parts"
        ) from None
    # One half twice joins into a valid mnemonic of another wallet. A mnemonic
    # whose own halves are the same looks no different, so --address decides
    if not address and len(set(reconstructed_parts)) < len(reconstructed_parts):
        unit = "groups" if standard.upper() == "SLIP39" else "parts"
        raise typer.BadParameter(
            f"Both {unit} hold the same half of the mnemonic, so the other half "
            "is missing. Give each half once, in the original order. If the two "
            "halves of your mnemonic are the same words, pass --address to "
            "confirm it."
        )
    # A split drops the mnemonic's own checksum, so only the address can show
    # that groups or parts are missing or swapped
    eth_addr = cli.bip39.eth(reconstructed)
    if address and address.lower() != eth_addr.lower():
        raise typer.BadParameter(
            "The recovered mnemonic does not derive --address. Check that every "
            "group or part is here and in its original order, and that the "
            "address was derived without a passphrase."
        )
    if not address:
        typer.echo(
            "Warning: no --address given. A missing or swapped group, or a "
            "mistyped BIP39 part, can still give a valid mnemonic of another "
            "wallet. Compare eth_addr with your record.",
            err=True,
        )
    output = {
        "standard": "BIP39",
        "mnemonic": reconstructed,
        "eth_addr": eth_addr,
        "required": required,
        "digits": digits,
    }
    typer.echo(json.dumps(output))


@app.command(help=version_help)
def version() -> None:
    """Display the installed package version."""
    typer.echo(f"v{__version__}")
    # Exit is needed for the --version flag callback to terminate execution.
    raise typer.Exit(code=0)


if __name__ == "__main__":
    app()
