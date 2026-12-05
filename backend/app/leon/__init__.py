"""Leon AI: the cybersecurity and networking assistant of SecureScope AI.

The package is split so that each concern can be read and tested on its own:

* ``config``      settings from the backend environment (Leon is off by default)
* ``providers``   the AI provider abstraction (one OpenAI-compatible adapter)
* ``context``     the caller's SecureScope data, read with the caller's token
* ``safety``      message validation and the checks that run around the provider
* ``limits``      the per-user request rate limit
* ``store``       conversations and data-sharing consent, kept in this process
* ``service``     the conversation service that ties the parts together
* ``middleware``  the request body size limit
* ``router``      the authenticated HTTP routes under ``/api/leon``

Leon never uses the service-role key and never accepts a user id from the
client: every request is authenticated with the existing Supabase access
token, and the user id comes from the verified token.
"""
