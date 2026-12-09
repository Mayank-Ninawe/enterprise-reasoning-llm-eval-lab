from uuid import UUID

from sqlalchemy import select

from backend.app.core.config import get_settings
from backend.app.db.models import Workspace, WorkspaceMember
from backend.app.db.session import build_session_factory


def main() -> None:
    settings = get_settings()
    workspace_id = UUID(settings.dev_workspace_id)
    engine, session_factory = build_session_factory(settings)
    try:
        with session_factory() as session:
            workspace = session.scalar(select(Workspace).where(Workspace.id == workspace_id))
            if workspace is None:
                workspace = Workspace(
                    id=workspace_id,
                    name="RuleTrace Local Workspace",
                    slug="ruletrace-local",
                    status="active",
                )
                session.add(workspace)
                session.flush()
            elif workspace.slug != "ruletrace-local" or workspace.status != "active":
                raise RuntimeError("Configured workspace exists with an unexpected identity or status.")

            membership = session.scalar(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == workspace_id,
                    WorkspaceMember.external_subject_id == settings.dev_subject,
                )
            )
            if membership is None:
                session.add(
                    WorkspaceMember(
                        workspace_id=workspace_id,
                        external_subject_id=settings.dev_subject,
                        role="owner",
                        status="active",
                    )
                )
            elif membership.status != "active" or membership.role not in {"owner", "admin"}:
                raise RuntimeError("Configured development membership is not an active administrator.")
            session.commit()
            print(f"Development workspace ready: {workspace_id}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()