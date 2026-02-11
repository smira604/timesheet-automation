"""
test_tenant_id.py

Test script to verify tenant ID extraction from WorkGuru API.
"""

from config import load_config
from workguru_client import WorkGuruClient

print("=" * 70)
print("Testing Tenant ID Extraction")
print("=" * 70)
print()

config = load_config()
client = WorkGuruClient(config)

print(f"\n✓ Authenticated User ID: {client.authenticated_user_id}")
print(f"✓ Tenant ID (from get_tenant_id()): {client.get_tenant_id()}")
print(f"✓ Tenant ID (stored): {client.tenant_id}")
