"""kent: PDF de correcciones de entregas en pull requests de GitHub, con Typst."""


def main() -> None:
    from .cli import app

    app()
