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
    BOOK_SKILL,
    HISTORY,
    MOST_PARTS,
    PARTS_SKILL,
    SHOPS_SKILL,
    SHOW_SKILL,
    SKILL,
    TLS,
    Appointment,
    BookingResult,
    Component,
    Facts,
    Finding,
    Line,
    Name,
    PartName,
    PartsResult,
    Place,
    SceneResult,
    ShopsResult,
    Strict,
    uid,
)

DISCOVERY = "/.well-known/agent-card.json"
URL = os.environ.get("DIAGNOSIS_URL", "http://127.0.0.1:8791")
SHOW_URL = os.environ.get("VISUALIZATION_URL", "http://127.0.0.1:8793")
PARTS_URL = os.environ.get("PARTS_URL", "http://127.0.0.1:8794")
SHOPS_URL = os.environ.get("SHOPS_URL", "http://127.0.0.1:8795")
CARD = {
    "name": "Diagnosis",
    "version": "1.8.0",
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


PARTS_CARD = {
    "name": "Parts",
    "version": "1.0.0",
    "description": "Compare made-up demo offers for car parts and link to real stores",
    "supportedInterfaces": [
        {
            "url": PARTS_URL + "/a2a",
            "protocolBinding": "JSONRPC",
            "protocolVersion": "1.0",
        }
    ],
    "capabilities": {"streaming": False, "pushNotifications": False},
    "defaultInputModes": ["application/json"],
    "defaultOutputModes": ["application/json"],
    "skills": [
        {
            "id": PARTS_SKILL,
            "name": "Compare part offers",
            "description": "Sort comparable demo offers by price",
            "tags": ["parts", "prices", "demo"],
        }
    ],
}


SHOPS_CARD = PARTS_CARD | {
    "name": "Shops",
    "version": "1.1.0",
    "description": "List repair shops in a city from public map data",
    "supportedInterfaces": [
        {
            "url": SHOPS_URL + "/a2a",
            "protocolBinding": "JSONRPC",
            "protocolVersion": "1.0",
        }
    ],
    "skills": [
        {
            "id": SHOPS_SKILL,
            "name": "Find repair shops",
            "description": "List shops near a city centre, closest first",
            "tags": ["repair", "shops", "canada"],
        },
        {
            "id": BOOK_SKILL,
            "name": "Practice booking",
            "description": "Book or cancel a time at a made-up garage, for the demo only",
            "tags": ["booking", "demo"],
        },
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


class PartsData(Strict):
    skill: Literal["compare-parts"] = PARTS_SKILL
    parts: list[PartName] = Field(min_length=1, max_length=MOST_PARTS)
    year: Annotated[int, Field(strict=True, ge=1900, le=2099)] | None = None
    make: Name | None = None
    model: Name | None = None


class PartsPart(Strict):
    data: PartsData


class PartsMessage(Message):
    parts: tuple[PartsPart]


class ShopsData(Strict):
    skill: Literal["find-shops"] = SHOPS_SKILL
    place: Place


class BookingData(Strict):
    skill: Literal["practice-booking"]
    appointment: Appointment


class ShopsPart(Strict):
    data: ShopsData | BookingData


class ShopsMessage(Message):
    parts: tuple[ShopsPart]


class Config(Strict):
    returnImmediately: Literal[False]
    acceptedOutputModes: tuple[Literal["application/json"]]


class Params(Strict):
    message: Message
    configuration: Config


class ShowParams(Params):
    message: ShowMessage


class PartsParams(Params):
    message: PartsMessage


class ShopsParams(Params):
    message: ShopsMessage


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


class Compare(RPC):
    method: Literal["SendMessage"]
    params: PartsParams


class AskShops(RPC):
    method: Literal["SendMessage"]
    params: ShopsParams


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
    data: Finding | SceneResult | PartsResult | ShopsResult | BookingResult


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


def message(kind, turn, context, data, pending=None, stream=False):
    return kind.model_validate(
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
                    "parts": [{"data": data}],
                },
            },
        }
    )


def send_message(turn, context, facts, pending=None, text="", history=(), stream=False):
    data = {"facts": facts, "text": text, "history": list(history)}
    return message(Send, turn, context, data, pending, stream)


def show_message(turn, context, component, highlight=()):
    data = {"component": component, "highlight": list(highlight)}
    return message(Show, turn, context, data)


def parts_message(turn, context, parts, facts):
    car = {k: getattr(facts, k) for k in ("year", "make", "model")}
    return message(Compare, turn, context, {"parts": parts, **car})


def shops_message(turn, context, city, near=None):
    return message(
        AskShops, turn, context, {"place": Place(city=city, near=near).model_dump()}
    )


def booking_message(turn, context, appointment):
    data = {"skill": BOOK_SKILL, "appointment": appointment.model_dump()}
    return message(AskShops, turn, context, data)


class AgentClient:
    """Calls one trusted agent, fixed at startup. Users never choose the address."""

    def __init__(self, url, key, card, seconds):
        self.url, self.key, self.card, self.seconds = url, key, card, seconds
        self.revision = None

    async def call(
        self, owner, request: Send | Show | Compare | AskShops | Control, emit=None
    ):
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


class PartsClient(AgentClient):
    def __init__(self):
        super().__init__(PARTS_URL, "PARTS_KEY", PARTS_CARD, 6)


class ShopsClient(AgentClient):
    def __init__(self):
        super().__init__(SHOPS_URL, "SHOPS_KEY", SHOPS_CARD, 6)


class BookingClient(AgentClient):
    """The Shops agent again, with time to save a booking."""

    def __init__(self):
        super().__init__(SHOPS_URL, "SHOPS_KEY", SHOPS_CARD, 14)
