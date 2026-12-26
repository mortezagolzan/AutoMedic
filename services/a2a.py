"""The AutoMedic task-only A2A 1.0 JSON-RPC profile."""

import asyncio
import os
from typing import Literal
from uuid import UUID

import httpx
from pydantic import TypeAdapter

from services.common import SKILL, TLS, Facts, Finding, Strict, uid

DISCOVERY = "/.well-known/agent-card.json"
URL = os.environ.get("DIAGNOSIS_URL", "http://127.0.0.1:8791")
CARD = {
    "name": "Diagnosis",
    "version": "1.2.0",
    "description": "Check conditional bulletin evidence and model-level recalls",
    "supportedInterfaces": [
        {"url": URL + "/a2a", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}
    ],
    "capabilities": {"streaming": False, "pushNotifications": False},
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


class Data(Strict):
    skill: Literal["assess-bulletin"] = SKILL
    facts: Facts


class InputPart(Strict):
    data: Data


class Message(Strict):
    messageId: UUID
    role: Literal["ROLE_USER"]
    contextId: UUID
    taskId: UUID | None = None
    parts: tuple[InputPart]


class Config(Strict):
    returnImmediately: Literal[False]
    acceptedOutputModes: tuple[Literal["application/json"]]


class Params(Strict):
    message: Message
    configuration: Config


class Reference(Strict):
    id: UUID


class RPC(Strict):
    jsonrpc: Literal["2.0"]
    id: UUID


class Send(RPC):
    method: Literal["SendMessage"]
    params: Params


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
    data: Finding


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


class CompleteTask(TaskRef):
    status: Completed
    artifacts: tuple[Artifact]


class OtherTask(TaskRef):
    status: Notice | Cancelled


Task = TypeAdapter(CompleteTask | OtherTask)


class TaskResult(Strict):
    task: CompleteTask | OtherTask


class Envelope(RPC):
    result: TaskResult | CompleteTask | OtherTask


def send_message(turn, context, facts, pending=None):
    return Send.model_validate(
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
                    "taskId": pending,
                    "parts": [{"data": {"skill": SKILL, "facts": facts}}],
                },
            },
        }
    )


class DiagnosisClient:
    def __init__(self):
        self.revision = None

    async def call(self, owner, request: Send | Control):
        headers = {
            "authorization": "Bearer " + os.environ["DIAGNOSIS_KEY"],
            "x-owner": owner,
            "A2A-Version": "1.0",
        }
        async with (
            asyncio.timeout(24 if os.getenv("D1_GATEWAY_URL") else 6),
            httpx.AsyncClient(
                base_url=URL, headers=headers, trust_env=False, timeout=25, verify=TLS
            ) as http,
        ):
            if self.revision != CARD["version"]:
                card = (await http.get(DISCOVERY)).raise_for_status().json()
                if card != CARD:
                    raise ValueError("Untrusted card, skill or interface")
                self.revision = card["version"]
            response = (
                await http.post(
                    "/a2a", json=request.model_dump(mode="json", exclude_none=True)
                )
            ).raise_for_status()
            envelope = Envelope.model_validate_json(response.content)
            if request.id != envelope.id:
                raise ValueError("Incorrect RPC identifier")
            if isinstance(request, Send):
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
