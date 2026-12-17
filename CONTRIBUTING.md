# Contributing to Pagoda

Thank you for your interest in contributing to Pagoda!

Pagoda is an open-source educational cryptocurrency project. Its goal is to help people understand blockchain concepts, cryptography, mining, wallets, and peer-to-peer networking through a practical Python implementation.

Contributions of all kinds are welcome.

## How to Contribute

You can contribute by:

- Reporting bugs and unexpected behavior.
- Suggesting improvements or new features.
- Improving documentation and examples.
- Fixing issues in the code.
- Adding or improving automated tests.
- Reviewing pull requests.

## Getting Started

1. Fork the Pagoda repository.
2. Clone your fork:

   ```bash
   git clone https://github.com/dineshg0pal/pagoda.git
   cd pagoda
   ```

3. Create a branch for your changes:

   ```bash
   git checkout -b feature/your-change
   ```

4. Make your changes.
5. Run the available checks and tests:

   ```bash
   python -m py_compile pagoda.py
   python -m pytest
   ```

6. Commit and push your changes:

   ```bash
   git add .
   git commit -m "Describe your changes"
   git push origin feature/your-change
   ```

7. Open a Pull Request against the `main` branch.

## Contribution Guidelines

Please try to:

- Keep changes focused and easy to review.
- Write clear, readable Python code.
- Follow the existing project structure and coding style.
- Add tests when introducing or changing functionality.
- Update documentation when behavior or usage changes.
- Avoid introducing unnecessary dependencies.
- Explain important design decisions in your pull request.

## Security-Sensitive Changes

Changes involving cryptography, wallet handling, private keys, transaction validation, mining, or peer-to-peer communication require particular care.

Please do not include real private keys, wallet passwords, recovery phrases, or other secrets in source code, commits, issues, or pull requests.

For suspected security vulnerabilities, follow the instructions in [SECURITY.md](SECURITY.md) rather than reporting them publicly.

## Pull Request Expectations

A good pull request should include:

- A clear description of the problem or improvement.
- The reason for the change.
- Relevant testing performed.
- Any documentation updates.
- Any known limitations or potential risks.

Please be respectful and constructive when discussing proposed changes.

## License

By contributing to Pagoda, you agree that your contributions will be distributed under the project's existing license.

Thank you for helping improve Pagoda!
