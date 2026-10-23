from rest_framework.authentication import TokenAuthentication


class QueryParamTokenAuthentication(TokenAuthentication):
    """
    Extends TokenAuthentication to support query parameter authentication
    (?token=<token_key> or ?auth_token=<token_key>).
    This allows <img>, <video>, and direct file links to securely authenticate
    when using TokenAuthentication in addition to SessionAuthentication.
    """
    def authenticate(self, request):
        token_key = request.query_params.get('token') or request.query_params.get('auth_token')
        if token_key:
            return self.authenticate_credentials(token_key)
        return None
