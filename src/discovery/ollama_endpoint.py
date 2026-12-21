"""Deployment-configured Ollama address shared by interactive inference clients."""
import os
from urllib.parse import urlsplit


def ollama_url(route):
    endpoint = os.environ.get('AXIOM_OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
    parsed = urlsplit(endpoint)
    if (parsed.scheme not in {'http', 'https'} or not parsed.hostname or parsed.username is not None
            or parsed.path or parsed.query or parsed.fragment):
        raise ValueError('AXIOM_OLLAMA_URL must be an HTTP(S) origin.')
    return endpoint + route
