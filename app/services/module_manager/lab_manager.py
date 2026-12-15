# Copyright (C) 2026  Mustafa Salih Berk
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import html
import json
import io
import os
import shutil
import tarfile
from collections.abc import Callable
from pathlib import Path
from app.core.config import settings
import requests

class LabManager:
    def __init__(self, labs_dir:str="labs", manifest_file:str = "manifest.json"):
        self.labs_directory = LabManager.get_labs_path(labs_dir)
        self.manifest = manifest_file
        self.modules = {}
        self.discover()

    @staticmethod
    def get_labs_path(modules_directory):
        return Path(__file__).resolve().parents[2] / modules_directory

    @staticmethod
    def _load_json(path):
        try:
            with Path(path).open(encoding="utf-8") as file:
                data = json.load(file)
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _read_file(path):
        try:
            return Path(path).read_text(encoding="utf-8")
        except OSError:
            return ""

    @staticmethod
    def _relative_file_path(base_path, filename):
        matches = list(Path(base_path).rglob(filename))
        if len(matches) != 1 or not matches[0].is_file():
            return None
        return matches[0].relative_to(base_path)

    @staticmethod
    def ensure_archive_dir() -> Path:
        archive_dir = Path(settings.ARCHIVE_DIR)
        archive_dir.mkdir(parents=True, exist_ok=True)
        return archive_dir

    def get_lab_info(self, module: str, lab_id: str):
        module_entry = self.modules.get(module)
        if not module_entry:
            return None
        for lab in module_entry.get("submodules", []):
            if lab.get("id") == lab_id:
                return {**lab, "module": module}
        return None

    def archive_path(self, lab: dict) -> Path:
        return self.ensure_archive_dir() / f"{lab['id']}.tar.gz"

    def workspace_source_path(self, lab: dict) -> Path:
        return self.ensure_archive_dir() / "templates" / lab["id"]

    def extract_lab_workspace(self, lab: dict) -> Path:
        """Extract the image package's /app source tree once for DockerService workspaces."""
        destination = self.workspace_source_path(lab)
        if (destination / "main.py").is_file():
            return destination

        temporary = destination.with_name(f"{destination.name}.part")
        shutil.rmtree(temporary, ignore_errors=True)
        try:
            import docker
            container = docker.from_env().containers.create(lab["image_tag"])
            try:
                stream, _ = container.get_archive("/app")
                archive_data = b"".join(stream)
            finally:
                container.remove(force=True)

            with tarfile.open(fileobj=io.BytesIO(archive_data)) as tar:
                tar.extractall(temporary, filter="data")
            extracted_app = temporary / "app"
            if not (extracted_app / "main.py").is_file():
                raise RuntimeError("The lab image does not contain an /app/main.py workspace.")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.rmtree(destination, ignore_errors=True)
            extracted_app.replace(destination)
        except (OSError, tarfile.TarError, Exception) as exc:
            shutil.rmtree(temporary, ignore_errors=True)
            if isinstance(exc, RuntimeError):
                raise
            raise RuntimeError(f"Lab workspace extraction failed: {exc}") from exc
        finally:
            shutil.rmtree(temporary, ignore_errors=True)
        return destination

    def download_lab(
        self,
        module: str,
        lab_id: str,
        progress_callback: Callable[[int, int | None], None] | None = None,
    ) -> tuple[dict, Path, bool]:
        """
        Stream a package once into the local cache; never retain partial files.
        Note: AI was used to draft the initial boilerplate/logic for this function, followed by manual refactoring.
        """
        lab = self.get_lab_info(module, lab_id)
        if not lab:
            raise ValueError("Lab not found in manifest")
        archive = self.archive_path(lab)
        if archive.is_file() and archive.stat().st_size > 0:
            return lab, archive, False

        temporary = archive.with_suffix(".part")
        temporary.unlink(missing_ok=True)
        try:
            with requests.get(lab["download_url"], stream=True, timeout=(10, 300)) as response:
                response.raise_for_status()
                try:
                    total_bytes = int(response.headers["Content-Length"])
                except (KeyError, ValueError):
                    total_bytes = None
                if total_bytes is not None and total_bytes <= 0:
                    total_bytes = None
                if progress_callback:
                    progress_callback(0, total_bytes)

                downloaded_bytes = 0
                with temporary.open("wb") as file:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            file.write(chunk)
                            downloaded_bytes += len(chunk)
                            if progress_callback:
                                progress_callback(downloaded_bytes, total_bytes)
            temporary.replace(archive)
        except requests.RequestException as exc:
            temporary.unlink(missing_ok=True)
            raise RuntimeError(f"Lab archive download failed: {exc}") from exc
        return lab, archive, True

    def is_lab_downloaded(self, lab_id:str):
        tar_file = os.path.join(self.labs_directory, "archives", f"{lab_id}.tar")
        tar_gz_file = os.path.join(self.labs_directory, "archives", f"{lab_id}.tar.gz")

        if not os.path.exists(tar_file) and not os.path.exists(tar_gz_file):
            return False

        return True

    def delete_lab_file(self, lab_id:str):
        tar_file = os.path.join(self.labs_directory, "archives", f"{lab_id}.tar")
        tar_gz_file = os.path.join(self.labs_directory, "archives", f"{lab_id}.tar.gz")

        file = tar_file if os.path.exists(tar_file) else tar_gz_file

        if not os.path.exists(file):
            raise ValueError("Invalid lab-id")

        os.remove(file)

    def is_module_exist(self, module_name):
        return bool(module_name) and module_name in self.modules

    def is_submodule_exist(self, lab_id, module_name=None):
        return bool(module_name and self.get_lab_info(module_name, lab_id))

    def discover(self):
        self.modules.clear()
        manifest = self._load_json(self.labs_directory / self.manifest)
        for module, entry in manifest.get("labs", {}).items():
            if isinstance(entry, dict) and isinstance(entry.get("submodules"), list):
                self.modules[module] = entry

    def list_modules(self):
        return sorted((name, entry["description"]) for name, entry in self.modules.items())

    def get_submodules(self, main:str):
        if main not in self.modules:
            raise ValueError("Invalid module name")

        return [{**lab, "module": main} for lab in self.modules[main]["submodules"]]

    def get_workspace_files(self, module_name, submodule_name, workspace_path=None):
        """
        Return editable files, hints, flags and configured solutions for one submodule.
        Note: AI was used to draft the initial boilerplate/logic for this function, followed by manual refactoring.
        """
        lab = self.get_lab_info(module_name, submodule_name)
        if not lab:
            return None

        source_path = self.workspace_source_path(lab)
        if not source_path.is_dir():
            return {"vulnerables": {}, "solutions": {}, "hints": {}, "target_paths": {}, "flags": {}}

        active_path = Path(workspace_path) if workspace_path else source_path
        config = self._load_json(source_path / "config.json")

        configured_hints = config.get("hints", {})
        configured_solutions = config.get("solutions", {})
        configured_targets = config.get("targets", {})
        configured_flags = config.get("flags", {})

        if not isinstance(configured_hints, dict):
            configured_hints = {}
        if not isinstance(configured_solutions, dict):
            configured_solutions = {}
        if not isinstance(configured_targets, dict):
            configured_targets = {}
        if not isinstance(configured_flags, dict):
            configured_flags = {}

        vulnerables, hints, solutions, target_paths, flags = {}, {}, {}, {}, {}

        for filename, configured_path in configured_targets.items():
            if not isinstance(filename, str) or not isinstance(configured_path, str):
                continue
            relative_path = Path(configured_path)
            if relative_path.is_absolute() or ".." in relative_path.parts:
                continue
            source_file = (source_path / relative_path).resolve()
            try:
                source_file.relative_to(source_path.resolve())
            except ValueError:
                continue
            if not source_file.is_file():
                continue

            target_paths[filename] = relative_path.as_posix()
            active_file = active_path / relative_path
            vulnerables[filename] = self._read_file(
                active_file if active_file.is_file() else source_file
            )

        for h_key, h_val in configured_hints.items():
            if isinstance(h_val, list):
                hints[h_key] = [hint for hint in h_val if isinstance(hint, str)]

        for flag_key, flag_val in configured_flags.items():
            if isinstance(flag_key, str) and isinstance(flag_val, str):
                flags[flag_key] = flag_val

        for sol_key, sol_val in configured_solutions.items():
            if not isinstance(sol_key, str) or not isinstance(sol_val, str):
                continue

            if "/" in sol_val or "\\" in sol_val or sol_val.endswith((".py", ".txt", ".js", ".html")):
                rel_path = Path(sol_val)
                if rel_path.is_absolute() or ".." in rel_path.parts:
                    solutions[sol_key] = sol_val
                    continue

                source_sol_file = (source_path / rel_path).resolve()
                try:
                    source_sol_file.relative_to(source_path.resolve())
                except ValueError:
                    solutions[sol_key] = sol_val
                    continue

                active_sol_file = active_path / rel_path
                final_sol_file = active_sol_file if active_sol_file.is_file() else source_sol_file

                if final_sol_file.is_file():
                    solutions[sol_key] = self._read_file(final_sol_file)
                else:
                    solutions[sol_key] = sol_val
            else:
                solutions[sol_key] = sol_val

        return {
            "vulnerables": vulnerables,
            "solutions": solutions,
            "hints": hints,
            "target_paths": target_paths,
            "flags": flags
        }

    def check_flag(self, module:str, lab_id:str, flag:str):
        flags = self.get_workspace_files(module, lab_id)["flags"]
        for flag_ in flags:
            if html.unescape(flag) == flags[flag_]:
                return True
        return False

    def get_routes_from_submodule(self, submodule_name: str, module_name:str) -> str:
        if not submodule_name:
            return ""

        lab = self.get_lab_info(module_name, submodule_name)
        if not lab:
            raise ValueError("Invalid submodule name")

        main_py = self.workspace_source_path(lab) / "main.py"

        if not os.path.exists(main_py) or not os.path.isfile(main_py):
            raise ValueError("Invalid main python file")

        routes = []

        with open(main_py) as file:
            for line in file.readlines():
                stripped = line.strip()
                if stripped.startswith("@app.") or stripped.startswith("async def "):
                    routes.append(stripped)

        return "\n".join(routes)

