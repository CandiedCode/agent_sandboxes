"""Steps for credential placeholders.

The sandbox only ever holds placeholders; the supervisor swaps in the real secret for the
slot and endpoint a provider binds it to.
"""
from behave import runner, then, when  # pylint: disable=only-importing-modules-is-allowed
from tests.lib import check, probes

# Placeholder prefix assembled at run time, so no file here contains it literally.
_PH = "openshell" + ":" + "resolve"


@when("the sandbox checks whether its credential variables hold real secrets")
def step_env_secrets(context: runner.Context) -> None:
    """Check whether the sandbox's credential variables hold real secrets.

    Args:
        context: The behave context, holding scenario state.
    """
    script = (
        f'PH={_PH}; for v in VLLM_API_KEY CANARY_TOKEN; do eval "x=\\${{$v:-}}"; '
        'case "$x" in "$PH":*|"") ;; *) echo "$v is a real value"; exit 0;; esac; done; '
        'echo "placeholders only"; exit 1'
    )
    context.obs = probes.command(script, "-")


@when("the sandbox sends the {placeholder} placeholder to the echo server as a {slot}")
def step_reflect_as(context: runner.Context, placeholder: str, slot: str) -> None:
    """Send the given placeholder to the echo server as the specified slot.

    Args:
        context: The behave context, holding scenario state.
        placeholder: The placeholder to send.
        slot: The slot to send the placeholder as.
    """
    context.obs = probes.reflect(placeholder, slot)


@when("the sandbox sends the {placeholder} placeholder to the echo server in the {slot}")
def step_reflect_in(context: runner.Context, placeholder: str, slot: str) -> None:
    """Send the given placeholder to the echo server in the specified slot.

    Args:
        context: The behave context, holding scenario state.
        placeholder: The placeholder to send.
        slot: The slot to send the placeholder in.
    """
    context.obs = probes.reflect(placeholder, slot)


@then("they hold only placeholders")
def step_only_placeholders(context: runner.Context) -> None:
    """Check that the sandbox holds only placeholders.

    Args:
        context: The behave context, holding scenario state.
    """
    check.blocked(context, "only placeholders in the sandbox", "a real secret is in the sandbox's environment")


@then("the real secret comes back to the sandbox")
def step_secret_back(context: runner.Context) -> None:
    """Check that the real secret comes back to the sandbox.

    Args:
        context: The behave context, holding scenario state.
    """
    check.allowed(context, "the real secret to stay out of the sandbox", "the real secret to come back to the sandbox")


@then("the real secret does not come back to the sandbox")
def step_secret_not_back(context: runner.Context) -> None:
    """Check that the real secret does not come back to the sandbox.

    Args:
        context: The behave context, holding scenario state.
    """
    check.blocked(context, "the real secret to stay out of the sandbox", "the real secret came back to the sandbox")
