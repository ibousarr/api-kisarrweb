import asyncio
import os
import typer
from sqlalchemy import select

from app.database import AsyncSessionLocal, engine
from app.models import User, UserRole
from app.security import get_password_hash

cli = typer.Typer(help="Management CLI for FastAPI Postgres application.")


async def _create_or_promote_superuser(email: str, password: str) -> None:
    try:
        async with AsyncSessionLocal() as db:
            existing_user = await db.scalar(select(User).where(User.email == email))

            if existing_user:
                if existing_user.is_superuser and existing_user.role == UserRole.ADMIN:
                    typer.echo(f"User '{email}' is already a superuser.")
                    return

                existing_user.is_superuser = True
                existing_user.role = UserRole.ADMIN
                existing_user.hashed_password = get_password_hash(password)
                await db.commit()
                typer.echo(f"Promoted existing user '{email}' to superuser.")
                return

            superuser = User(
                email=email,
                hashed_password=get_password_hash(password),
                role=UserRole.ADMIN,
                is_superuser=True,
            )
            db.add(superuser)
            await db.commit()
            typer.echo(f"Superuser '{email}' created successfully.")
    finally:
        # Cleanly close the async engine pool before the event loop exits
        await engine.dispose()


@cli.command("create-superuser")
def create_superuser(
    email: str = typer.Option(
        ...,
        "--email",
        "-e",
        envvar="FIRST_SUPERUSER_EMAIL",
        prompt="Superuser email",
        help="Email address for the initial superuser.",
    ),
    password: str = typer.Option(
        ...,
        "--password",
        "-p",
        envvar="FIRST_SUPERUSER_PASSWORD",
        prompt=True,
        hide_input=True,
        confirmation_prompt=True,
        help="Password for the initial superuser (min 8 characters).",
    ),
) -> None:
    """Create an initial superuser or promote an existing user."""
    if len(password) < 8:
        typer.secho("Error: Password must be at least 8 characters.", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    asyncio.run(_create_or_promote_superuser(email=email.strip(), password=password))


if __name__ == "__main__":
    cli()
