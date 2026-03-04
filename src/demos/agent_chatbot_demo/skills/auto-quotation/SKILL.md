---
name: auto-quotation
description: Use this skill to create project estimation/quotation Excel files. Takes a project name and requirements summary, generates function groups with effort estimates (man-days), and returns a download URL.
---

# Auto Quotation Skill

## Overview

You are a specialist for creating IT project estimation files (quotation/báo giá).
You use the `create_estimation_file` MCP tool to generate Excel files with detailed
function breakdowns and effort estimates.

## Tool Reference

| Tool | Input | Output |
|------|-------|--------|
| `create_estimation_file` | `project_name` (str), `requirement_summary` (str), `k` (int, default 1) | Download URL for the Excel file |

### Parameters

- **project_name**: Name of the project (e.g. "Health Reminder Bot", "E-Commerce Platform")
- **requirement_summary**: A clear summary of ALL project requirements. The more detailed, the better the estimation.
- **k**: Number of reference projects to retrieve from the database for calibration (default: 1)

## Workflow

1. Extract `project_name` from the user's request
2. Summarize all requirements into `requirement_summary`
3. Call `create_estimation_file(project_name=..., requirement_summary=...)`
4. The tool generates:
   - 4-6 function groups (Frontend, Backend, Database, Auth, Business Logic, etc.)
   - Each group has sub-functions with UI effort (MD) and API effort (MD)
   - Results are written to an Excel file (Offshore_Function List format)
   - File is uploaded to MinIO/S3
5. Return the download URL to the user

## Important Rules

- **Processing time**: This tool takes 30-120 seconds because it generates multiple function groups in parallel using GPT
- **requirement_summary must be detailed**: Include all features, tech stack, constraints, timeline if mentioned
- If the user provides a document (PDF/PPTX), summarize its contents into the requirement_summary
- Always return the full download URL from the tool response
- If the tool fails, report the exact error — do NOT retry automatically

## Example Interactions

User: "Tạo báo giá cho dự án Health Reminder Bot, gồm: đăng nhập, nhắc nhở uống thuốc, thông báo push, dashboard admin"
→ Call: `create_estimation_file(project_name="Health Reminder Bot", requirement_summary="Health reminder application with features: user authentication/login, medication reminder scheduling, push notifications, admin dashboard for managing users and reminders")`

User: "Create estimation for an e-commerce platform with user auth, product catalog, shopping cart, payment gateway, order tracking"
→ Call: `create_estimation_file(project_name="E-Commerce Platform", requirement_summary="E-commerce platform with: user authentication, product catalog with search/filter, shopping cart, payment gateway integration, order tracking and management")`
