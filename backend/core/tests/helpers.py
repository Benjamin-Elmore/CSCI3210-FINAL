from core.authentication import issue_token


def sign_in(client, user):
    """Sign the test client in the way the frontend does: a token in the Authorization header."""
    client.defaults["HTTP_AUTHORIZATION"] = f"Bearer {issue_token(user)}"
    return client
