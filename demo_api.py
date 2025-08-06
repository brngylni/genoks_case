#!/usr/bin/env python3
"""
Demo script showing how the multi-tenant API would work.
This simulates the API responses without requiring a running server.
"""

import json

def demo_api_usage():
    print("=== Multi-Tenant Django REST API Demo ===\n")
    
    print("1. Creating a new Center (Tenant):")
    print("POST /api/centers/")
    create_center_request = {
        "name": "Medical Center A",
        "description": "A medical research center",
        "domain": "medical-a.localhost"
    }
    print(f"Request: {json.dumps(create_center_request, indent=2)}")
    
    create_center_response = {
        "message": "Center \"Medical Center A\" created successfully",
        "center": {
            "id": 1,
            "schema_name": "medical_center_a",
            "name": "Medical Center A", 
            "description": "A medical research center",
            "created_at": "2024-01-01T12:00:00Z",
            "updated_at": "2024-01-01T12:00:00Z"
        },
        "domain": "medical-a.localhost",
        "schema_name": "medical_center_a"
    }
    print(f"Response: {json.dumps(create_center_response, indent=2)}\n")
    
    print("2. Creating a User (Public Schema):")
    print("POST /api/users/")
    create_user_request = {
        "username": "john_doe",
        "email": "john@example.com",
        "first_name": "John",
        "last_name": "Doe",
        "center": 1
    }
    print(f"Request: {json.dumps(create_user_request, indent=2)}")
    
    create_user_response = {
        "id": 1,
        "username": "john_doe",
        "email": "john@example.com",
        "first_name": "John",
        "last_name": "Doe",
        "is_active": True,
        "center": 1,
        "center_name": "Medical Center A",
        "created_at": "2024-01-01T12:00:00Z",
        "updated_at": "2024-01-01T12:00:00Z"
    }
    print(f"Response: {json.dumps(create_user_response, indent=2)}\n")
    
    print("3. Creating a Sample (Tenant-specific Schema):")
    print("POST http://medical-a.localhost:8000/api/samples/")
    create_sample_request = {
        "name": "Blood Sample #001",
        "description": "Patient blood sample for analysis",
        "sample_type": "blood",
        "status": "pending",
        "created_by": "john_doe"
    }
    print(f"Request: {json.dumps(create_sample_request, indent=2)}")
    
    create_sample_response = {
        "id": 1,
        "name": "Blood Sample #001",
        "description": "Patient blood sample for analysis",
        "sample_type": "blood",
        "status": "pending",
        "created_by": "john_doe",
        "created_at": "2024-01-01T12:00:00Z",
        "updated_at": "2024-01-01T12:00:00Z"
    }
    print(f"Response: {json.dumps(create_sample_response, indent=2)}\n")
    
    print("4. Getting Tenant Information:")
    print("GET http://medical-a.localhost:8000/api/samples/tenant_info/")
    tenant_info_response = {
        "schema_name": "medical_center_a",
        "tenant_name": "Medical Center A",
        "samples_count": 1
    }
    print(f"Response: {json.dumps(tenant_info_response, indent=2)}\n")
    
    print("=== Key Features Demonstrated ===")
    print("✅ Schema-based multi-tenancy")
    print("✅ Automatic schema creation for new Centers")
    print("✅ Domain-based tenant routing") 
    print("✅ Data isolation between tenants")
    print("✅ Public schema for shared data (Centers, Users)")
    print("✅ Tenant-specific schemas for isolated data (Samples)")
    print("✅ RESTful API with full CRUD operations")
    print("✅ Docker containerization")

if __name__ == "__main__":
    demo_api_usage()