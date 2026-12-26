"""The AutoMedic task-only A2A 1.0 JSON-RPC profile.

A streamed message gives working status updates with the checked text so far. The finished
task ends the stream and is the only result that counts.
"""

import asyncio
import os
from typing import Annotated, Literal
from uuid import UUID

import httpx
from pydantic import Field, TypeAdapter

from services.common import (
    HISTORY,
    SHOW_SKILL,
    SKILL,
    TLS,
    Component,
    Facts,
    Finding,
    Line,
    SceneResult,
    Strict,
    uid,
)

DISCOVERY = "/.well-known/agent-card.json"
URL = os.environ.get("DIAGNOSIS_URL", "http://127.0.0.1:8791")
SHOW_URL = os.environ.get("VISUALIZATION_URL", "http://127.0.0.1:8793")
CARD = {
    "name": "Diagnosis",
    "version": "1.5.0",
    "description": "Check conditional bulletin evidence and model-level recalls",
    "supportedInterfaces": [
        {"url": URL + "/a2a", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}
    ],
    "capabilities": {"streaming": True, "pushNotifications": False},
    "defaultInputModes": ["application/json"],
    "defaultOutputModes": ["application/json"],
    "skills": [
        {
            "id": SKILL,
            "name": "Bulletin review",
            "description": "Look up vehicle and code evidence",
            "tags": ["ignition", "brakes", "recalls"],
        }
    ],
}


SHOW_CARD = {
    "name": "Visualization",
    "version": "1.0.0",
    "description": "Choose a reviewed 3D view of a generic car part",
    "supportedInterfaces": [
        {
            "url": SHOW_URL + "/a2a",
            "protocolBinding": "JSONRPC",
            "protocolVersion": "1.0",
        }
    ],
    "capabilities": {"streaming": False, "pushNotifications": False},
    "defaultInputModes": ["application/json"],
    "defaultOutputModes": ["application/json"],
    "skills": [
        {
            "id": SHOW_SKILL,
            "name": "Show a part",
            "description": "Open a front disc brake or coil-on-plug view",
            "tags": ["brakes", "ignition", "3d"],
        }
    ],
}


class Data(Strict):
    skill: Literal["assess-bulletin"] = SKILL
    facts: Facts
    text: Annotated[str, Field(max_length=1000)] = ""
    history: list[Line] = Field(default=[], max_length=HISTORY)


class InputPart(Strict):
    data: Data


class Message(Strict):
    messageId: UUID
    role: Literal["ROLE_USER"]
    contextId: UUID
    taskId: UUID | None = None
    parts: tuple[InputPart]


class ShowData(Strict):
    skill: Literal["show-component"] = SHOW_SKILL
    component: Component
    highlight: list[Component] = Field(default=[], max_length=3)


class ShowPart(Strict):
    data: ShowData


class ShowMessage(Message):
    parts: tuple[ShowPart]


class Config(Strict):
    returnImmediately: Literal[False]
    acceptedOutputModes: tuple[Literal["application/json"]]


class Params(Strict):
    message: Message
    configuration: Config


class ShowParams(Params):
    message: ShowMessage


class Reference(Strict):
    id: UUID


class RPC(Strict):
    jsonrpc: Literal["2.0"]
    id: UUID


class Send(RPC):
    method: Literal["SendMessage", "SendStreamingMessage"]
    params: Params


class Show(RPC):
    method: Literal["SendMessage"]
    params: ShowParams


class Control(RPC):
    method: Literal["GetTask", "CancelTask"]
    params: Reference


class ReplyPart(Strict):
    text: str


class Reply(Strict):
    messageId: UUID
    role: Literal["ROLE_AGENT"]
    parts: tuple[ReplyPart]


class Notice(Strict):
    state: Literal["TASK_STATE_INPUT_REQUIRED", "TASK_STATE_FAILED"]
    message: Reply


class ResultPart(Strict):
    data: Finding | SceneResult


class Artifact(Strict):
    artifactId: UUID
    parts: tuple[ResultPart]


class TaskRef(Strict):
    id: UUID
    contextId: UUID


class Completed(Strict):
    state: Literal["TASK_STATE_COMPLETED"]


class Cancelled(Strict):
    state: Literal["TASK_STATE_CANCELED"]


class Working(Strict):
    state: Literal["TASK_STATE_WORKING"]
    message: Reply


class StatusUpdate(Strict):
    taskId: UUID
    contextId: UUID
    status: Working


class UpdateResult(Strict):
    statusUpdate: StatusUpdate


class CompleteTask(TaskRef):
    status: Completed
    artifacts: tuple[Artifact]


class OtherTask(TaskRef):
    status: Notice | Cancelled


Task = TypeAdapter(CompleteTask | OtherTask)


class TaskResult(Strict):
    task: CompleteTask | OtherTask


class Envelope(RPC):
    result: TaskResult | UpdateResult | CompleteTask | OtherTask


def send_message(turn, context, facts, pending=None, text="", history=(), stream=False):
    return Send.model_validate(
        {
            "jsonrpc": "2.0",
            "id": uid(),
            "method": "SendStreamingMessage" if stream else "SendMessage",
            "params": {
                "configuration": {
                    "returnImmediately": False,
                    "acceptedOutputModes": ["application/json"],
                },
                "message": {
                    "role": "ROLE_USER",
                    "messageId": turn,
                    "contextId": context,
                    "taskId": pending,
                    "parts": [
                        {
                            "data": {
                                "skill": SKILL,
                                "facts": facts,
                                "text": text,
                                "history": list(history),
                            }
                        }
                    ],
                },
            },
        }
    )


def show_message(turn, context, component, highlight=()):
    return Show.model_validate(
        {
            "jsonrpc": "2.0",
            "id": uid(),
            "method": "SendMessage",
            "params": {
                "configuration": {
                    "returnImmediately": False,
                    "acceptedOutputModes": ["application/json"],
                },
                "message": {
                    "role": "ROLE_USER",
                    "messageId": turn,
                    "contextId": context,
                    "parts": [
                        {
                            "data": {
                                "skill": SHOW_SKILL,
                                "component": component,
                                "highlight": list(highlight),
                            }
                        }
                    ],
                },
            },
        }
    )


class AgentClient:
    """Calls one trusted agent, fixed at startup. Users never choose the address."""

    def __init__(self, url, key, card, seconds):
        self.url, self.key, self.card, self.seconds = url, key, card, seconds
        self.revision = None

    async def call(self, owner, request: Send | Show | Control, emit=None):
        """Return the task. `emit` receives the text of each update of a stream."""
        headers = {
            "authorization": "Bearer " + os.environ[self.key],
            "x-owner": owner,
            "A2A-Version": "1.0",
        }
        async with (
            asyncio.timeout(self.seconds),
            httpx.AsyncClient(
                base_url=self.url,
                headers=headers,
                trust_env=False,
                timeout=self.seconds,
                verify=TLS,
            ) as http,
        ):
            if self.revision != self.card["version"]:
                card = (await http.get(DISCOVERY)).raise_for_status().json()
                if card != self.card:
                    raise ValueError("Untrusted card, skill or interface")
                self.revision = card["version"]
            body = request.model_dump(mode="json", exclude_none=True)
            envelope = None
            if request.method == "SendStreamingMessage":
                async with http.stream("POST", "/a2a", json=body) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        envelope = Envelope.model_validate_json(
                            line.removeprefix("data: ")
                        )
                        if request.id != envelope.id:
                            raise ValueError("Incorrect RPC identifier")
                        if not isinstance(envelope.result, UpdateResult):
                            break
                        update = envelope.result.statusUpdate
                        if update.contextId != request.params.message.contextId:
                            raise ValueError("Incorrect task")
                        if emit:
                            emit(update.status.message.parts[0].text)
            else:
                response = (await http.post("/a2a", json=body)).raise_for_status()
                envelope = Envelope.model_validate_json(response.content)
            if not envelope or request.id != envelope.id:
                raise ValueError("Incorrect RPC identifier")
            if not isinstance(request, Control):
                if not isinstance(envelope.result, TaskResult):
                    raise TypeError("Task result required")
                task = envelope.result.task
                msg = request.params.message
                if task.contextId != msg.contextId or (
                    msg.taskId and task.id != msg.taskId
                ):
                    raise ValueError("Incorrect task")
                return task
            if (
                isinstance(envelope.result, TaskResult)
                or envelope.result.id != request.params.id
            ):
                raise ValueError("Incorrect task reference")
            return envelope.result


class DiagnosisClient(AgentClient):
    def __init__(self):
        super().__init__(URL, "DIAGNOSIS_KEY", CARD, 28)


class VisualizationClient(AgentClient):
    def __init__(self):
        super().__init__(SHOW_URL, "VISUALIZATION_KEY", SHOW_CARD, 5)
