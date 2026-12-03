import json
from backend.app.main import app
all_routes = []
for r in app.routes:
    all_routes.append({'path': getattr(r,'path',None), 'methods': list(getattr(r,'methods',[]))})
print('total routes', len(all_routes))
print(json.dumps(all_routes, indent=2))
