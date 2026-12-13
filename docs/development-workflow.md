cat > docs/development-workflow.md <<'EOF'
# Development Workflow

## Branch Rules

- main is the integration branch.
- Never commit directly to main.
- Use short-lived feature branches.
- Open a PR for every change.
- At least one reviewer must approve each PR.
- Role 4 handles final merging.

## Branch Naming

- ingestion/feature-name
- extraction/feature-name
- ai/feature-name
- backend/feature-name
- frontend/feature-name
- evaluation/feature-name

## Mock Mode

USE_MOCKS=true  -> Use example patient JSON.
USE_MOCKS=false -> Use real APIs.

## Contract Changes

1. Create a branch.
2. Modify the relevant contract.
3. Update example-patient.json.
4. Notify all team members.
5. Get team approval through the PR.
EOF