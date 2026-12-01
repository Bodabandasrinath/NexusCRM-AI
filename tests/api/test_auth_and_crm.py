"""API integration tests for Auth, RBAC, Customers, Leads, CSV import/export, Deals, Tickets, and Dashboard."""


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_auth_lifecycle_and_rbac(client):
    # 1. First user registers -> becomes Super Admin
    r1 = client.post(
        "/api/auth/register",
        json={
            "email": "admin@nexuscrm.ai",
            "full_name": "Super Admin",
            "password": "AdminPassword123!",
        },
    )
    assert r1.status_code == 201
    admin_data = r1.json()
    assert admin_data["user"]["role"]["name"] == "Super Admin"
    admin_token = admin_data["access_token"]

    # 2. Second user registers -> defaults to Sales Representative
    r2 = client.post(
        "/api/auth/register",
        json={
            "email": "rep@nexuscrm.ai",
            "full_name": "Alex Rep",
            "password": "RepPassword123!",
            "role_name": "Super Admin",  # privilege escalation attempt must be ignored
        },
    )
    assert r2.status_code == 201
    rep_data = r2.json()
    assert rep_data["user"]["role"]["name"] == "Sales Representative"
    rep_token = rep_data["access_token"]

    # 3. Rep cannot access admin audit logs
    r_forbidden = client.get("/api/auth/audit-logs", headers=_auth_header(rep_token))
    assert r_forbidden.status_code == 403

    # 4. Super Admin can access audit logs
    r_logs = client.get("/api/auth/audit-logs", headers=_auth_header(admin_token))
    assert r_logs.status_code == 200
    assert len(r_logs.json()) >= 2

    # 5. Refresh token rotation
    r_ref = client.post("/api/auth/refresh", json={"refresh_token": rep_data["refresh_token"]})
    assert r_ref.status_code == 200
    assert r_ref.json()["access_token"]

    # 6. Forgot + reset password
    r_forgot = client.post("/api/auth/forgot-password", json={"email": "rep@nexuscrm.ai"})
    assert r_forgot.status_code == 200
    reset_token = r_forgot.json()["reset_token"]

    r_reset = client.post(
        "/api/auth/reset-password",
        json={"token": reset_token, "new_password": "NewRepPassword123!"},
    )
    assert r_reset.status_code == 200

    r_login = client.post(
        "/api/auth/login",
        json={"email": "rep@nexuscrm.ai", "password": "NewRepPassword123!"},
    )
    assert r_login.status_code == 200


def test_crm_end_to_end_flows(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "manager@nexuscrm.ai",
            "full_name": "Morgan Manager",
            "password": "ManagerPass123!",
        },
    )
    token = reg.json()["access_token"]
    headers = _auth_header(token)

    # Create lead
    lead_res = client.post(
        "/api/leads",
        headers=headers,
        json={
            "full_name": "Taylor Prospect",
            "email": "taylor@globex.com",
            "company_name": "Globex Corp",
            "industry": "FinTech",
            "company_size": "201-500",
            "lead_source": "Referral",
            "budget": 35000.0,
        },
    )
    assert lead_res.status_code == 201
    lead_id = lead_res.json()["id"]

    # CSV import & export
    csv_payload = "full_name,email,company_name,industry,lead_source,budget\nSam Lee,sam@lee.io,Lee Co,SaaS,Organic,12000\n"
    imp_res = client.post(
        "/api/leads/import",
        headers=headers,
        files={"file": ("leads.csv", csv_payload.encode("utf-8"), "text/csv")},
    )
    assert imp_res.status_code == 200
    assert imp_res.json()["imported"] == 1

    exp_res = client.get("/api/leads/export", headers=headers)
    assert exp_res.status_code == 200
    assert "Globex Corp" in exp_res.text

    # Convert lead -> creates Customer + Deal
    conv_res = client.post(f"/api/leads/{lead_id}/convert", headers=headers)
    assert conv_res.status_code == 200
    customer_id = conv_res.json()["customer_id"]
    deal_id = conv_res.json()["deal_id"]
    assert customer_id and deal_id

    # Move deal across pipeline Kanban
    move_res = client.patch(
        f"/api/deals/{deal_id}/stage",
        headers=headers,
        json={"stage": "Closed Won", "note": "Signed MSA"},
    )
    assert move_res.status_code == 200
    assert move_res.json()["stage"] == "Closed Won"
    assert move_res.json()["probability"] == 100

    # Create ticket & resolve it
    tck_res = client.post(
        "/api/tickets",
        headers=headers,
        json={
            "subject": "API Key Rotation",
            "priority": "high",
            "category": "Security",
            "customer_id": customer_id,
        },
    )
    assert tck_res.status_code == 201
    ticket_id = tck_res.json()["id"]

    res_tck = client.put(
        f"/api/tickets/{ticket_id}",
        headers=headers,
        json={"status": "Resolved", "csat_score": 5},
    )
    assert res_tck.status_code == 200
    assert res_tck.json()["resolution_hours"] is not None

    # Customer 360 profile
    prof = client.get(f"/api/customers/{customer_id}/profile", headers=headers)
    assert prof.status_code == 200
    assert len(prof.json()["tickets"]) == 1

    # Dashboard overview reflects real DB counts
    dash = client.get("/api/dashboard/overview", headers=headers)
    assert dash.status_code == 200
    kpis = dash.json()["kpis"]
    assert kpis["total_customers"] == 1
    assert kpis["total_leads"] == 2
    assert kpis["total_deals"] == 1
