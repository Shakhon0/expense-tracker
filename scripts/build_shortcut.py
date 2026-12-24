"""Build the iPhone shortcut «Записать трату»: dictate a phrase → POST /hooks/say → show the answer.

  python -m scripts.build_shortcut   # writes docs/iphone-shortcut/say.shortcut

Apple only imports signed shortcuts, and signing works on a Mac signed in to iCloud:
  shortcuts sign --mode anyone --input say.shortcut --output "Записать трату.shortcut"
The personal key is not in the file: Shortcuts asks for it when the shortcut is added.
"""

import plistlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "iphone-shortcut" / "say.shortcut"
URL = "https://moi-dengi.onrender.com/hooks/say"

KEY_ID = "5B0C1F5E-6B0B-4C39-9F0B-0C6D3E0A1001"
SPEECH_ID = "5B0C1F5E-6B0B-4C39-9F0B-0C6D3E0A1002"
REPLY_ID = "5B0C1F5E-6B0B-4C39-9F0B-0C6D3E0A1003"
MESSAGE_ID = "5B0C1F5E-6B0B-4C39-9F0B-0C6D3E0A1004"


def text(value: str) -> dict:
    return {"Value": {"string": value, "attachmentsByRange": {}}, "WFSerializationType": "WFTextTokenString"}


def output_of(uuid: str, name: str) -> dict:
    return {"OutputUUID": uuid, "Type": "ActionOutput", "OutputName": name}


def text_from(uuid: str, name: str) -> dict:
    """A text field that holds nothing but another action's result."""
    return {
        "Value": {"string": "\ufffc", "attachmentsByRange": {"{0, 1}": output_of(uuid, name)}},
        "WFSerializationType": "WFTextTokenString",
    }


def fields(**items: dict) -> dict:
    return {
        "Value": {
            "WFDictionaryFieldValueItems": [
                {"WFItemType": 0, "WFKey": text(k.replace("_", "-")), "WFValue": v} for k, v in items.items()
            ]
        },
        "WFSerializationType": "WFDictionaryFieldValue",
    }


def action(name: str, **params) -> dict:
    return {"WFWorkflowActionIdentifier": f"is.workflow.actions.{name}", "WFWorkflowActionParameters": params}


def shortcut() -> dict:
    return {
        "WFWorkflowClientVersion": "2605.0.5",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowIcon": {"WFWorkflowIconStartColor": 4292093695, "WFWorkflowIconGlyphNumber": 59771},
        "WFWorkflowTypes": ["NCWidget", "WatchKit"],
        "WFWorkflowInputContentItemClasses": [],
        "WFWorkflowOutputContentItemClasses": [],
        "WFWorkflowHasShortcutInputVariables": False,
        "WFWorkflowImportQuestions": [
            {
                "ActionIndex": 0,
                "Category": "Parameter",
                "ParameterKey": "WFTextActionText",
                "DefaultValue": "",
                "Text": "Вставьте ключ из приложения (Ещё → Быстрая кнопка)",
            }
        ],
        "WFWorkflowActions": [
            action("gettext", UUID=KEY_ID, WFTextActionText=""),
            action("dictatetext", UUID=SPEECH_ID, WFDictateTextStopListening="After Pause"),
            action(
                "downloadurl",
                UUID=REPLY_ID,
                WFURL=URL,
                WFHTTPMethod="POST",
                ShowHeaders=True,
                WFHTTPHeaders=fields(X_Api_Key=text_from(KEY_ID, "Text")),
                WFHTTPBodyType="JSON",
                WFJSONValues=fields(text=text_from(SPEECH_ID, "Dictated Text")),
            ),
            action(
                "getvalueforkey",
                UUID=MESSAGE_ID,
                WFDictionaryKey="message",
                WFInput={
                    "Value": output_of(REPLY_ID, "Contents of URL"),
                    "WFSerializationType": "WFTextTokenAttachment",
                },
            ),
            action("showresult", Text=text_from(MESSAGE_ID, "Dictionary Value")),
        ],
    }


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(plistlib.dumps(shortcut()))
    print("built", OUT)


if __name__ == "__main__":
    main()
