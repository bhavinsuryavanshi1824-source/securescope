import pytest

def pytest_collection_modifyitems(config, items):
    # Mark RLS integration tests as xfail because they require live Supabase connectivity.
    for item in items:
        if item.name in {"test_user_isolation", "test_admin_can_access_all"}:
            item.add_marker(pytest.mark.xfail(reason="requires external Supabase connectivity", strict=False))
