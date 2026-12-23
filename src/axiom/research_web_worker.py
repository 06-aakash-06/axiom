"""Process-isolated HTTPS request entry point. Input and output are JSON."""
import base64
import json
import sys
from src.axiom.analytical_contracts import Budget
from src.axiom.external_research import _SafeHTTPS


def main():
    request = json.load(sys.stdin)
    client = _SafeHTTPS()
    budget = Budget(**request['budget'])
    if request.get('provider') == 'tavily':
        url, body, kind = client.post_tavily(request['query'], request['api_key'], budget=budget,
                                            domains=request.get('domains'))
    else:
        url, body, kind = client.get(request['url'], budget=budget)
    json.dump({'url': url, 'body': base64.b64encode(body).decode(), 'content_type': kind}, sys.stdout)

if __name__ == '__main__':
    main()
