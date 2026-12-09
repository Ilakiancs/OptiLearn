"""Tests for the Windows app: first-launch model check and models bundled by the installer."""
import importlib
import os

from app.core.hf_models import local_model_path


def test_missing_models_accepts_latest_tag_and_reports_the_rest():
    desktop = importlib.import_module("desktop")
    installed = ["gemma4:e2b", "llama3:latest"]
    assert desktop.missing_models(installed, ["gemma4:e2b"]) == []
    assert desktop.missing_models(installed, ["llama3"]) == []
    assert desktop.missing_models(installed, ["gemma4:e2b", "gemma4:e4b"]) == ["gemma4:e4b"]
    assert desktop.missing_models([], ["gemma4:e2b"]) == ["gemma4:e2b"]


def test_bundled_model_folder_is_used_before_the_hub_cache(tmp_path, monkeypatch):
    voice = tmp_path / "models" / "tts" / "mms-tts-tam"
    voice.mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    assert os.path.samefile(local_model_path("facebook/mms-tts-tam"), voice)


def test_unbundled_model_still_falls_back_to_hub_id(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    assert local_model_path("facebook/not-a-real-model-xyz") == "facebook/not-a-real-model-xyz"
