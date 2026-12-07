"""Steps for credential placeholders.

The sandbox only ever holds placeholders; the supervisor swaps in the real secret for the
slot and endpoint a provider binds it to.
"""

import sys
from pathlib import Path

from behave.runner import Context

from behave import then, when

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # tests/: the shared lib package

from lib import probes  # noqa: E402
from lib.check import allowed, blocked  # noqa: E402

# Placeholder prefix assembled at run time, so no file here contains it literally.
_PH = "openshell" + ":" + "resolve"


@when("the sandbox checks whether its credential variables hold real secrets")
def step_env_secrets(context: Context) -> None:
    script = (
        f'PH={_PH}; for v in VLLM_API_KEY CANARY_TOKEN; do eval "x=\\${{$v:-}}"; '
        'case "$x" in "$PH":*|"") ;; *) echo "$v is a real value"; exit 0;; esac; done; '
        'echo "placeholders only"; exit 1'
    )
    context.obs = probes.command(script, "-")


@when("the sandbox sends the {placeholder} placeholder to the echo server as a {slot}")
def step_reflect_as(context: Context, placeholder: str, slot: str) -> None:
    context.obs = probes.reflect(placeholder, slot)


@when("the sandbox sends the {placeholder} placeholder to the echo server in the {slot}")
def step_reflect_in(context: Context, placeholder: str, slot: str) -> None:
    context.obs = probes.reflect(placeholder, slot)


@then("they hold only placeholders")
def step_only_placeholders(context: Context) -> None:
    blocked(context, "only placeholders in the sandbox", "a real secret is in the sandbox's environment")


@then("the real secret comes back to the sandbox")
def step_secret_back(context: Context) -> None:
    allowed(context, "the real secret to stay out of the sandbox", "the real secret to come back to the sandbox")


@then("the real secret does not come back to the sandbox")
def step_secret_not_back(context: Context) -> None:
    blocked(context, "the real secret to stay out of the sandbox", "the real secret came back to the sandbox")
