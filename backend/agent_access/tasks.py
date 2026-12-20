"""Daily clean-up of pilot sign-in codes, tokens and abandoned clients."""

from app.celery import app

from . import oauth


@app.task()
def clean_up_agent_sign_ins():
    return oauth.clean_up()
