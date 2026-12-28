"""TickTick API Client."""

import json

from aiohttp import ClientResponse, ClientSession

from ..const import (
    COMPLETE_TASK,
    CREATE_PROJECT,
    CREATE_TASK,
    DELETE_PROJECT,
    DELETE_TASK,
    GET_PROJECT,
    GET_PROJECTS,
    GET_PROJECTS_WITH_TASKS,
    GET_TASK,
    UPDATE_PROJECT,
    UPDATE_TASK,
)
from .models.project import Kind, Project
from .models.project_with_tasks import ProjectWithTasks
from .models.task import Task


class TickTickAuthError(Exception):
    """TickTick rejected the access token."""


class TickTickServerError(Exception):
    """TickTick answered with a server error (5xx), which is usually brief."""


def _project_body(
    name: str | None,
    color: str | None,
    sortOrder: int | None,
    viewMode: str | None,
    kind: str | None,
) -> str:
    """Serialize the given project fields to json, leaving out unset ones."""
    fields = {
        "name": name,
        "color": color,
        "sortOrder": sortOrder,
        "viewMode": viewMode,
        "kind": kind,
    }
    return json.dumps({k: v for k, v in fields.items() if v is not None})


class TickTickAPIClient:
    """TickTick API Client."""

    def __init__(self, access_token: str, session: ClientSession) -> None:
        """Initialize the TickTick API client."""
        self._headers = {"Authorization": f"Bearer {access_token}"}
        self._session = session

    # === Task Scope ===
    async def get_task(
        self, projectId: str, taskId: str, returnAsJson: bool = False
    ) -> Task:
        """Return a task."""
        response = await self._get(GET_TASK.format(projectId=projectId, taskId=taskId))
        if returnAsJson:
            return response

        return Task.from_dict(response)

    async def create_task(self, task: Task, returnAsJson: bool = False) -> Task:
        """Create a task."""
        json = task.toJSON()
        response = await self._post(CREATE_TASK, json)
        if returnAsJson:
            return response

        return Task.from_dict(response)

    async def update_task(self, task: Task, returnAsJson: bool = False) -> Task:
        """Update a task."""
        json = task.toJSON()
        response = await self._post(UPDATE_TASK.format(taskId=task.id), json)
        if returnAsJson:
            return response

        return Task.from_dict(response)

    async def complete_task(self, projectId: str, taskId: str, returnAsJson = False) -> str:
        """Complete a task.
        
        Note: returnAsJson parameter is unused but maintained for consistency with other methods.
        """
        return await self._post(
            COMPLETE_TASK.format(projectId=projectId, taskId=taskId)
        )

    async def delete_task(self, projectId: str, taskId: str, returnAsJson = False) -> str:
        """Delete a task.
                
        Note: returnAsJson parameter is unused but maintained for consistency with other methods.
        """
        return await self._delete(
            DELETE_TASK.format(projectId=projectId, taskId=taskId)
        )

    # === Project Scope ===
    async def get_projects(self, returnAsJson: bool = False) -> list[Project]:
        """Return a dict of all projects basic informations."""
        response = await self._get(GET_PROJECTS)
        if returnAsJson:
            return response

        mappedResponse = [Project.from_dict(project) for project in response]
        filtered_projects = list(
            filter(
                lambda project: project.kind == Kind.TASK and not project.closed,
                mappedResponse,
            )  # Filtering out for now Notes
        )
        return filtered_projects

    async def get_project_with_tasks(self, projectId: str, returnAsJson: bool = False) -> list[ProjectWithTasks]:
        """Return a dict of tasks for project."""
        response = await self._get(GET_PROJECTS_WITH_TASKS.format(projectId=projectId))
        if returnAsJson:
            return response

        return ProjectWithTasks.from_dict(response)

    async def get_project(self, projectId: str, returnAsJson: bool = False) -> Project:
        """Return a project's basic information."""
        response = await self._get(GET_PROJECT.format(projectId=projectId))
        if returnAsJson:
            return response

        return Project.from_dict(response)

    async def create_project(
        self,
        name: str,
        color: str | None = None,
        sortOrder: int | None = None,
        viewMode: str | None = None,
        kind: str | None = None,
        returnAsJson: bool = False,
    ) -> Project:
        """Create a project."""
        body = _project_body(name, color, sortOrder, viewMode, kind)
        response = await self._post(CREATE_PROJECT, body)
        if returnAsJson:
            return response

        return Project.from_dict(response)

    async def update_project(
        self,
        projectId: str,
        name: str | None = None,
        color: str | None = None,
        sortOrder: int | None = None,
        viewMode: str | None = None,
        kind: str | None = None,
        returnAsJson: bool = False,
    ) -> Project:
        """Update a project; only the given fields are sent."""
        body = _project_body(name, color, sortOrder, viewMode, kind)
        response = await self._post(UPDATE_PROJECT.format(projectId=projectId), body)
        if returnAsJson:
            return response

        return Project.from_dict(response)

    async def delete_project(self, projectId: str, returnAsJson: bool = False) -> str:
        """Delete a project."""
        return await self._delete(DELETE_PROJECT.format(projectId=projectId))

    async def _get(self, url: str) -> ClientResponse:
        response = await self._session.get(f"https://{url}", headers=self._headers)
        return await self._get_response(response)

    async def _post(self, url: str, json_body: str | None = None) -> ClientResponse:
        self._headers["Content-Type"] = "application/json"
        response = await self._session.post(
            f"https://{url}",
            headers=self._headers,
            data=json_body if json_body else None,
        )
        return await self._get_response(response)

    async def _delete(self, url: str) -> ClientResponse:
        response = await self._session.delete(f"https://{url}", headers=self._headers)
        return await self._get_response(response)

    async def _get_response(
        self, response: ClientResponse
    ) -> tuple[ClientResponse, bool]:
        if response.status < 400:
            try:
                json_data = await response.json()
            except Exception:  # noqa: BLE001
                return {"status": "Success"}

            if json_data is None:  # Handle case when the response body is null
                return {"status": "Success"}
            return json_data
        if response.status == 401:
            raise TickTickAuthError(
                f"Unsucessful response from TickTick, status code: {response.status}"
            )
        try:
            content = await response.json()
        except Exception:  # noqa: BLE001
            # A gateway error may come as an HTML page
            content = await response.text()
        message = (
            f"Unsucessful response from TickTick, status code: {response.status}, "
            f"content: {content}"
        )
        if response.status >= 500:
            raise TickTickServerError(message)
        raise Exception(message)  # noqa: TRY002
