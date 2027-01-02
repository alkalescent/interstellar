# interstellar

[![CI](https://github.com/alkalescent/interstellar/actions/workflows/release.yml/badge.svg)](https://github.com/alkalescent/interstellar/actions/workflows/release.yml)
[![PyPI version](https://badge.fury.io/py/interstellar.svg)](https://pypi.org/project/interstellar/)
[![Python 3.13+](https://img.shields.io/badge/python-3.13+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A command-line tool for managing cryptocurrency mnemonics using BIP39 and SLIP39 standards. This tool allows you to split, combine, and convert mnemonic phrases for secure key management.

## ✨ Features

- **BIP39 Support**: Validate and split BIP39 mnemonic phrases
- **SLIP39 Support**: Create Shamir Secret Sharing (SLIP39) shares from mnemonics
- **Splitting**: Deconstruct a 24-word mnemonic into two 12-word parts, each with its own checksum
- **Share Reconstruction**: Reconstruct mnemonics from SLIP39 shares with threshold requirements
- **Digit Mode**: Convert mnemonics to/from numeric format for easier backup (1-indexed: BIP39 uses 1-2048, SLIP39 uses 1-1024)
- **Address Check**: Confirm a reconstructed mnemonic against the Ethereum address recorded when it was deconstructed

## 💖 Support

Love this tool? Your support means the world! ❤️

<table align="center">
  <tr>
    <th>Currency</th>
    <th>Address</th>
    <th>QR</th>
  </tr>
  <tr>
    <td><strong>₿ BTC</strong></td>
    <td><code>bc1qwn7ea6s8wqx66hl5rr2supk4kv7qtcxnlqcqfk</code></td>
    <td><img src="assets/qr_btc.png" width="80" /></td>
  </tr>
  <tr>
    <td><strong>Ξ ETH</strong></td>
    <td><code>0x7cdB1861AC1B4385521a6e16dF198e7bc43fDE5f</code></td>
    <td><img src="assets/qr_eth.png" width="80" /></td>
  </tr>
  <tr>
    <td><strong>ɱ XMR</strong></td>
    <td><code>463fMSWyDrk9DVQ8QCiAir8TQd4h3aRAiDGA8CKKjknGaip7cnHGmS7bQmxSiS2aYtE9tT31Zf7dSbK1wyVARNgA9pkzVxX</code></td>
    <td><img src="assets/qr_xmr.png" width="80" /></td>
  </tr>
  <tr>
    <td><strong>◈ BNB</strong></td>
    <td><code>0x7cdB1861AC1B4385521a6e16dF198e7bc43fDE5f</code></td>
    <td><img src="assets/qr_bnb.png" width="80" /></td>
  </tr>
</table>

## 📦 Installation

### Homebrew (macOS/Linux)

```bash
brew install alkalescent/tap/interstellar
```

### PyPI (Recommended)

```bash
uv tool install interstellar
```

Then check the command. If your shell does not find it, run `uv tool update-shell` and open a new terminal.

```bash
interstellar version
interstellar --help
```

### From Source

Clone the repository and install in development mode:

```bash
git clone https://github.com/alkalescent/interstellar.git
cd interstellar
make install DEV=1  # Install with dev dependencies
uv run interstellar --help
```

### Pre-built Binaries

Download from [GitHub Releases](https://github.com/alkalescent/interstellar/releases):

| Variant | Description | Format |
|---------|-------------|--------|
| **Portable** | Single file that unpacks itself to a temporary folder at each start | `interstellar-{os}-portable` (`.exe` on Windows) |
| **Fast** | Folder that starts without unpacking | `interstellar-{os}-fast.tar.gz` |

> **Note**: In the filenames and commands, replace `{os}` with your operating system (e.g., `linux`, `macos`). The examples below use `linux`. For Windows, you may need to use a tool like 7-Zip to extract `.tar.gz` archives.

Check a download against the release's `SHA256SUMS` before you run it, or check its build attestation with the [GitHub CLI](https://cli.github.com/):
```bash
sha256sum -c SHA256SUMS --ignore-missing
gh attestation verify interstellar-linux-portable -R alkalescent/interstellar
```

For **Portable**, download and run directly:
```bash
chmod +x interstellar-linux-portable
./interstellar-linux-portable --help
```

For **Fast**, extract the archive and run from within:
```bash
tar -xzf interstellar-linux-fast.tar.gz
./cli.dist/interstellar --help
```

### Build from Source

Build your own binaries using [Nuitka](https://nuitka.net/), which needs a C compiler:

```bash
git clone https://github.com/alkalescent/interstellar.git
cd interstellar
make install DEV=1  # Install with dev dependencies, which include Nuitka

# Build portable, a single file: ./interstellar
MODE=onefile make build

# Build fast, a folder: ./cli.dist/interstellar
MODE=standalone make build
```

## 🚀 Usage

The CLI provides two main commands: `deconstruct` and `reconstruct`.

### Deconstruct Command

Split a BIP39 mnemonic into multiple parts or SLIP39 shares.

**From a hidden prompt:**
```bash
interstellar deconstruct
```

With neither `--mnemonic` nor `--filename`, the command prompts for the mnemonic and hides what you type. The prompt reads from the terminal, so pass a file with `--filename` instead of piping it in. It takes one line, and refuses a paste that has more. Then it prints how many words it read. Check that number: a terminal without bracketed paste can send the second line of a paste too late to be noticed, and the 12 words before it can be a valid mnemonic of a different wallet.

**From file:**
```bash
interstellar deconstruct --filename seed.txt
```

**From command line:**
```bash
interstellar deconstruct --mnemonic "your 24 word mnemonic phrase here..."
```

> **Warning**: A mnemonic passed with `--mnemonic`, or shares passed with `--shares`, are saved in your shell's history file and show in the process list while the command runs. Use the prompt or `--filename` instead.

**Options:**
- `--mnemonic`: BIP39 mnemonic to deconstruct, saved in shell history (default: empty, prompts unless `--filename` is given)
- `--filename`: File holding the BIP39 mnemonic on one line (default: empty)
- `--standard`: Output format: `BIP39` or `SLIP39` (default: `SLIP39`)
- `--required`: SLIP39 shares needed from each group to reconstruct (default: `2`)
- `--total`: SLIP39 shares to make for each group (default: `3`)
- `--digits`: Output numeric format instead of words (default: `false`)

The mnemonic must be in English and have 12, 15, 18, 21, or 24 words. For SLIP39, `--required` and `--total` take 1 of 1, or M of N with 2 <= M <= N <= 16. `--help` lists the short form of each option.

**Output Format (JSON):**

For BIP39:
```json
[
  {"standard": "BIP39", "mnemonic": "first part words...", "eth_addr": "0x...", "digits": false},
  {"standard": "BIP39", "mnemonic": "second part words...", "eth_addr": "0x...", "digits": false}
]
```

For SLIP39:
```json
{
  "standard": "SLIP39",
  "shares": [
    ["share1 group1", "share2 group1", "share3 group1"],
    ["share1 group2", "share2 group2", "share3 group2"]
  ],
  "eth_addr": "0x...",
  "split": 2,
  "digits": false
}
```

`eth_addr` is the first Ethereum address (`m/44'/60'/0'/0/0`, without a passphrase) derived from a mnemonic. In BIP39 output, each part's `eth_addr` belongs to that part. In SLIP39 output, it belongs to the full mnemonic: record it with the shares and pass it to `reconstruct --address`. With `--standard BIP39`, the full mnemonic's address goes to stderr, apart from the parts, so that a part does not say which wallet it opens. `split` is 2 when a 24-word mnemonic is split into two 12-word halves, each with its own group of shares, and 1 otherwise.

**Example: Create SLIP39 shares**
```bash
interstellar deconstruct \
  --standard SLIP39 \
  --required 2 \
  --total 3
```

**Example: Split into BIP39 parts**
```bash
interstellar deconstruct --standard BIP39
```

### Reconstruct Command

Reconstruct a BIP39 mnemonic from shares or parts.

**From a hidden prompt:**
```bash
interstellar reconstruct --address 0x...
```

With neither `--shares` nor `--filename`, the command prompts for the shares and hides what you type. Give them all on one line, with commas between shares and semicolons between groups. Give each group exactly its required number of shares: two for 2-of-3, even when you have all three.

**From file:**
```bash
interstellar reconstruct --filename shares.txt --address 0x...
```

**From command line (semicolon and comma delimited):**
```bash
interstellar reconstruct --shares "group1_share1,group1_share2;group2_share1,group2_share2"
```

**Options:**
- `--shares`: Shares to reconstruct, formatted as semicolon-separated groups with comma-separated shares, saved in shell history (default: empty, prompts unless `--filename` is given)
- `--filename`: File containing shares, one group per line with commas between shares (default: empty)
- `--standard`: Input format: `BIP39` or `SLIP39` (default: `SLIP39`)
- `--digits`: Input is in numeric format (default: `false`)
- `--address`: The full mnemonic's address, which `deconstruct` prints (default: empty, no check)

Groups and parts must all be there, in their original order. Swapped ones, or one half by itself, still form a valid mnemonic of a different wallet, and so does a 12-word part with a mistyped word one time in 16. The same half given twice is refused, unless `--address` confirms a mnemonic whose two halves are the same words. Pass `--address` to make the command fail when the recovered mnemonic derives a different address. Without it, the command prints a warning to stderr.

**Output Format (JSON):**
```json
{
  "standard": "BIP39",
  "mnemonic": "reconstructed 24 word mnemonic phrase...",
  "eth_addr": "0x...",
  "required": 2,
  "digits": false
}
```

`required` is the SLIP39 threshold read from the shares, and 0 for BIP39 parts. `digits` says how the input was given: the recovered mnemonic is always in words.

**Example: Reconstruct from SLIP39 shares at the prompt**
```bash
interstellar reconstruct --standard SLIP39 --address 0x...
```

**Example: Reconstruct from file**
```bash
interstellar reconstruct --filename shares.txt --standard SLIP39 --address 0x...
```

### Other SLIP39 Tools

**Shares made with another tool:** A SLIP39 set can have groups of its own. Give the whole set as one group here, with commas between all its shares: the required number from each group, and only as many groups as the set requires.

**Shares made here, in another tool:** Join each group without a passphrase. The secret is BIP39 entropy, which a BIP39 tool turns into words. The two groups of a 24-word mnemonic hold one half of its entropy each, so put the halves together in order first. The other tool has to know SLIP39's extendable flag, which the standard has had since May 2024. Every SLIP39 tool must read the 20-word shares of 12-word and 24-word mnemonics, and may refuse the longer ones of 15, 18, and 21-word mnemonics.

Passphrases and hardware wallets have limits of their own, listed under [Security](#-security).

## 📁 Files

### Input Files

**For deconstruct command:**
The file must hold one mnemonic, with all its words on one line and no commas (blank lines are skipped):
```
word1 word2 word3 ... word24
```

A file with more lines or other text is refused, because part of a longer mnemonic can be a valid mnemonic of a different wallet.

**For reconstruct command:**
Shares should be grouped by line, in their original order, with comma-separated shares within each group (blank lines are skipped):
```
group1_share1,group1_share2
group2_share1,group2_share2
```

For example, with a 24-word mnemonic split 2-of-3. All shares of one group start with the same three words:
```
database scared academic acid ... (20 words),database scared academic always ... (20 words)
pharmacy spew academic acid ... (20 words),pharmacy spew academic agency ... (20 words)
```

BIP39 parts go one per line in their original order, and need `--standard BIP39`.

### Command-Line Format

When using `--shares` or the prompt:
- Use commas (`,`) to separate shares within a group
- Use semicolons (`;`) to separate groups
- Example: `"group1_share1,group1_share2;group2_share1,group2_share2"`

### JSON Output

`deconstruct` and `reconstruct` print JSON to stdout, and prompts and warnings to stderr:

```bash
# Extract just the shares
interstellar deconstruct --filename seed.txt | jq -r '.shares'

# Extract the reconstructed mnemonic
interstellar reconstruct --filename shares.txt --address 0x... | jq -r '.mnemonic'

# Save output to a new file that only you can read (the prompt still shows in the terminal)
umask 077
interstellar deconstruct > output.json
```

### Exit Codes

A command exits with 0 on success and with 2 when an option or an input is wrong. The error names the problem without printing the mnemonic or the shares. Closing a prompt exits with 1. In a pipe, such as the ones to `jq` above, the shell reports only the last command's code, unless you run `set -o pipefail` first.

## 🧪 Testing

Run the test suite:
```bash
make test
```

Run with coverage reporting (requires 90% coverage, set in `pyproject.toml`):
```bash
make cov
```

## 🔐 Security

⚠️ **Important Security Considerations:**

- **Run on an airgapped machine or a fresh [Tails](https://tails.net) installation via USB with networking disabled**
- Never share your seed phrase or private keys
- Store mnemonic backups securely in multiple physical locations
- SLIP39 shares should be distributed to different secure locations
- A 24-word mnemonic is split into two halves of 128 bits. Whoever holds a 12-word part, or enough shares of one group, knows that half, and only the other half still protects the wallet, as strongly as a 12-word mnemonic would
- Use the digit format for metal plate backups or other durable storage
- Always verify reconstructed mnemonics match the original, for example with `reconstruct --address`
- Give mnemonics and shares at the prompt or with `--filename`: `--mnemonic` and `--shares` save them in shell history and show them in the process list
- A mnemonic or share that you copy stays on the clipboard until something else is copied. Clipboard managers keep a history of it, and a clipboard shared between devices sends it to them. Turn both off before you copy, and copy something else afterward
- The commands print their result in the terminal, where it stays in the scrollback, and a terminal that logs its sessions writes it to disk. Clear the scrollback or close the window once you have written the result down
- Delete every file that held a mnemonic or shares once you are done. A deleted file can stay recoverable on a disk, while Tails [clears everything at shutdown](https://tails.net/about/index.en.html)
- Passphrases are unsupported. SLIP39 shares made with a passphrase in another tool, such as a hardware wallet, recover to a different mnemonic here with no error, and `eth_addr` is always derived without a BIP39 passphrase
- Shares made here hold the mnemonic's BIP39 entropy. A wallet that supports SLIP39, such as a hardware wallet, uses the secret in the shares [as its BIP32 seed](https://github.com/satoshilabs/slips/blob/master/slip-0039.md#specification-for-backing-up-bip-0032-hierarchical-deterministic-wallets), so these shares open a different, empty wallet there. Recover them with this tool and enter the mnemonic instead. Shares made by such a wallet recover here to the mnemonic of a different wallet with no error, even without a passphrase, so never replace them with that mnemonic
- This tool is for educational and personal use only

### Quantum Computers

- **Shares.** No known quantum algorithm breaks the split. Whoever has one half of a 24-word mnemonic still has to find the other 128 bits: about 2^128 guesses, or about 2^64 steps with Grover's algorithm, one after another on each quantum computer
- **Published Keys.** A large enough quantum computer could find the private key behind any public key that others can see. In Bitcoin these are Taproot (`bc1p`) outputs, addresses that hold coins after they have been spent from, payments waiting for confirmation, and extended public keys given to a service. An Ethereum account shows its key with its first transaction. Splitting a mnemonic does not protect those coins
- **New Address Types.** Drafts such as [BIP 360](https://github.com/bitcoin/bips/blob/master/bip-0360.mediawiki) would add Bitcoin outputs that hide the public key while coins are unspent. It leaves BIP39 mnemonics as they are, so a mnemonic restored here stays valid. No such draft is active as of January 2027

## 🏗️ Architecture

The CLI consists of the following modules:

- **`tools.py`**: Core BIP39 and SLIP39 implementation
  - `BIP39` class: Mnemonic generation, validation, splitting
  - `SLIP39` class: Shamir Secret Sharing implementation

- **`cli.py`**: Command-line interface using Typer
  - `deconstruct`: Split mnemonics into parts/shares
  - `reconstruct`: Rebuild mnemonics from parts/shares

- **`prompt.py`**: Hidden prompt that takes one line and refuses a paste with more

- **`wallet.py`** / **`keccak.py`**: Ethereum address derivation in pure Python

The tests are in `tests/`, one file per module. `test_compat.py` recovers shares that earlier releases made. `test_reference.py` compares the CLI with `reference.py`, which has SLIP39 and BIP39 a second time, written from the standards' texts. `test_prompt.py` types and pastes at the prompt in a pseudo terminal. `test_cli_record.py` holds about 200 command lines to the exit codes, output, and prompts in `cli_record.json`.

## 📖 Examples

### Secure Backup Strategy

1. Take the 24-word BIP39 mnemonic of your wallet (this tool does not make one)
2. Split it into 2 parts (two 12-word mnemonics)
3. Convert each part to SLIP39 shares (2-of-3)
4. Distribute 6 total shares across secure locations, with a record of the full mnemonic's `eth_addr`
5. To recover, need 2 shares from each group (4 shares total), in their original order

```bash
# Let only you read the files made in this shell
umask 077

# On Linux, work in a folder that is kept in memory
cd "$(mktemp -d -p /dev/shm)"

# Deconstruct (outputs JSON)
interstellar deconstruct \
  --standard SLIP39 \
  --required 2 \
  --total 3 > shares.json

# Extract the shares and the address to record
jq -r '.shares, .eth_addr' shares.json

# Write the first two shares of each group in the input file's format
jq -r '.shares[] | .[:2] | join(",")' shares.json > shares.txt

# Reconstruct from file and check the address
interstellar reconstruct --filename shares.txt --standard SLIP39 --address 0x...

# Or at the hidden prompt
interstellar reconstruct --standard SLIP39 --address 0x...

# Once every share is on its backup, delete the files that hold them
rm shares.json shares.txt
```

## 🔒 Cryptotag Odin 7 Backup Guide

The [Cryptotag Odin 7](https://cryptotag.io/products/odin/) is a titanium hexagonal prism system designed for SLIP39 backups. This guide explains how to use interstellar with Odin 7 for secure 24-word BIP39 seed storage.

### Overview

A 24-word BIP39 seed is split into **2 wallet parts** (12 words each), and each part is converted to **3 SLIP39 shares** (20 words each). This creates **6 total shares** that fit on 6 Odin hexagons, with 1 test hexagon for verification. Each part encodes half of the seed's entropy with a checksum of its own, so cutting the seed's words in half does not give the parts.

| Wallet Part | Shares | Hexagons |
|-------------|--------|----------|
| Wallet 1 (first half) | Share 1, 2, 3 | Hexagons 1-3 |
| Wallet 2 (second half) | Share 1, 2, 3 | Hexagons 4-6 |
| Test | For verification | Hexagon 7 |

### Store: Creating Shares with --digits

```bash
# Generate SLIP39 shares in digit format for metal engraving
interstellar deconstruct \
  --required 2 \
  --total 3 \
  --digits
```

Output structure:
```json
{
  "standard": "SLIP39",
  "shares": [
    ["wallet1_share1 (20 numbers)", "wallet1_share2", "wallet1_share3"],
    ["wallet2_share1 (20 numbers)", "wallet2_share2", "wallet2_share3"]
  ],
  "eth_addr": "0x...",
  "split": 2,
  "digits": true
}
```

Record `eth_addr` for the restore step.

### Hexagon Face Layout

Each Odin hexagon has 6 faces. Here's how to engrave them:

```
┌───────────────────────────────────────────────────┐
│                 FACE 1: METADATA                  │
├─────────────────────────┬─────────────────────────┤
│  Total:  3                             Share:  1  │
│  Thresh: 2                             Wallet: 1  │
└─────────────────────────┴─────────────────────────┘

┌───────────────────────────────────────────────────┐
│                 FACE 2: WORDS 1-4                 │
├────────────┬────────────┬────────────┬────────────┤
│                                                   │
│  1: [----]    2: [----]    3: [----]    4: [----] │
└────────────┴────────────┴────────────┴────────────┘

┌───────────────────────────────────────────────────┐
│                 FACE 3: WORDS 5-8                 │
├────────────┬────────────┬────────────┬────────────┤
│                                                   │
│  5: [----]    6: [----]    7: [----]    8: [----] │
└────────────┴────────────┴────────────┴────────────┘

... (Faces 4-6 continue pattern through word 20)
```

### Restore: Reconstructing from Shares

To recover your seed, you need **2 shares from each wallet part** (4 shares total).

1. Create a file `shares.txt` with your digit shares (comma-separated within each wallet group, one group per line):

```
123 456 789 ... 20 numbers, 234 567 890 ... 20 numbers
345 678 901 ... 20 numbers, 456 789 012 ... 20 numbers
```

Line 1 contains 2 shares from wallet 1, line 2 contains 2 shares from wallet 2. Swapped lines recover a different valid mnemonic, which `--address` rejects.

2. Reconstruct:

```bash
interstellar reconstruct --filename shares.txt --digits --address 0x...
```

### Security Notes

- Store each hexagon in a **different physical location**
- With 2-of-3 threshold, losing 1 hexagon per wallet part is recoverable
- The test hexagon can verify your engraving is correct before distributing

## 📚 Dependencies

- `mnemonic`: BIP39 mnemonic implementation
- `shamir-mnemonic`: SLIP39 Shamir Secret Sharing
- `typer`: Modern CLI framework

Ethereum address derivation is pure Python, in `wallet.py` and `keccak.py`.

[Renovate](https://docs.renovatebot.com/) keeps the packages and the GitHub Actions current. `.github/workflows/renovate.yml` runs it daily, after each run that passes on one of its branches, and on dispatch. It uses a GitHub App's token (the secrets `RENOVATE_APP_ID` and `RENOVATE_APP_PRIVATE_KEY`), and ends with a notice until both exist. `renovate.json` holds the rules:

- **Schedule**: pull requests open on the 1st of the month (UTC), and rebase and merge on any day
- **Release Age**: a release waits 7 days, also in a lock refresh (`exclude-newer` in `pyproject.toml`)
- **Renovate Merges**: minor, patch, and digest updates of the Actions and nuitka in one pull request, and ruff and ty in another, each once every check passes
- **A Person Merges**: the packages the tool runs on, since it handles seed phrases. They move in the monthly `uv.lock` refresh, with everything they bring in, and in security updates. Also majors, and Python's next minor, whose pull request names the places Renovate does not change
- **typer**: stays below 0.29, which requires pydantic and its compiled core, so every package installed at runtime is pure Python (`tests/test_lock.py`). The bound goes once a typer release requires no compiled package
- **Checks**: Test, Smoke Binary, and Smoke Homebrew. The jobs that hold a write token or TestPyPI access skip Renovate's branches
- **Releases**: an update's commit ends with `[skip release]`, so merging it publishes no version, and the next release carries it. A security update releases a patch version, and needs the repository's Dependabot alerts on

## 📄 License

MIT License. See [LICENSE](LICENSE) for details.

The pre-built binaries also hold software from other projects. Its licenses are in `cli.dist/THIRD_PARTY_NOTICES.txt` for the fast variant, and in the `.licenses.txt` file next to each portable file on the releases page.
