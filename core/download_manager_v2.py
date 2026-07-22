from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional


HOME_URL = "https://ts.uppolice.gov.in/Certificate_v2/Home.aspx"


class DownloadManagerV2:
    """Worker-compatible Internet CVR Hindi download engine."""

    def __init__(self, database, browser_manager, config_manager, logger=None):
        self.database = database
        self.browser_manager = browser_manager
        self.config = config_manager
        self.logger = logger
        self.download_dir = Path(self.config.download_path)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self._stop_requested = False

    def _log_info(self, message: Any):
        if self.logger and hasattr(self.logger, "info"):
            self.logger.info(str(message))

    def _log_warning(self, message: Any):
        if self.logger and hasattr(self.logger, "warning"):
            self.logger.warning(str(message))

    def _log_error(self, message: Any):
        if self.logger and hasattr(self.logger, "error"):
            self.logger.error(str(message))

    def stop(self):
        self._stop_requested = True
        self._log_info("Download stop requested.")

    def _external_stop_requested(self, stop_callback=None, is_stop_requested=None) -> bool:
        for callback in (stop_callback, is_stop_requested):
            if not callable(callback):
                continue
            try:
                if bool(callback()):
                    return True
            except Exception:
                continue
        return False

    def _should_stop(self, stop_callback=None, is_stop_requested=None) -> bool:
        return bool(
            self._stop_requested
            or self._external_stop_requested(stop_callback, is_stop_requested)
        )

    def _interruptible_sleep(
        self,
        seconds: float,
        stop_callback=None,
        is_stop_requested=None,
        interval: float = 0.1,
    ) -> bool:
        deadline = time.monotonic() + max(0.0, float(seconds))
        while time.monotonic() < deadline:
            if self._should_stop(stop_callback, is_stop_requested):
                return False
            remaining = deadline - time.monotonic()
            time.sleep(min(interval, max(0.0, remaining)))
        return True

    @staticmethod
    def _emit_message(callback: Optional[Callable], message: Any):
        if callable(callback):
            callback(str(message))

    @staticmethod
    def _emit_error(callback: Optional[Callable], message: Any):
        if callable(callback):
            callback(str(message))

    @staticmethod
    def _emit_current_item(callback: Optional[Callable], item: Any):
        if callable(callback):
            callback(str(item))

    @staticmethod
    def _emit_progress(callback: Optional[Callable], current: int, total: int):
        if not callable(callback):
            return
        try:
            callback(int(current), int(total))
            return
        except TypeError:
            pass
        percent = int((current / total) * 100) if total else 0
        callback(percent)

    def run(
        self,
        batch_id,
        progress_callback=None,
        message_callback=None,
        error_callback=None,
        current_item_callback=None,
        stop_callback=None,
        is_stop_requested=None,
    ) -> Dict[str, Any]:
        return self.download_pending_jobs(
            batch_id=batch_id,
            progress_callback=progress_callback,
            message_callback=message_callback,
            error_callback=error_callback,
            current_item_callback=current_item_callback,
            stop_callback=stop_callback,
            is_stop_requested=is_stop_requested,
        )

    def download_pending_jobs(
        self,
        batch_id,
        progress_callback=None,
        message_callback=None,
        error_callback=None,
        current_item_callback=None,
        stop_callback=None,
        is_stop_requested=None,
    ) -> Dict[str, Any]:
        started_at = time.monotonic()
        self._stop_requested = False

        page = self.browser_manager.get_page()
        if page is None:
            raise RuntimeError("Browser not started or Internet portal session unavailable.")

        self._prepare_portal(page, message_callback)

        jobs = self.database.get_jobs_by_status(
            batch_id=batch_id,
            field_name="download_status",
            status="Pending",
            as_dict=True,
        )

        total = len(jobs)
        processed = downloaded = failed = skipped = 0
        self._emit_progress(progress_callback, 0, total)

        if total == 0:
            return self._build_result(0, 0, 0, 0, 0, False, started_at)

        self._emit_message(
            message_callback,
            f"Internet download queue loaded. Total pending: {total}",
        )

        stopped = False

        for index, job in enumerate(jobs, start=1):
            if self._should_stop(stop_callback, is_stop_requested):
                stopped = True
                break

            job_id = job["id"]
            certificate_no = str(job["certificate_no"]).strip()
            self._emit_current_item(current_item_callback, certificate_no)
            self._emit_message(message_callback, f"Downloading CVR Hindi: {certificate_no}")

            if not certificate_no:
                failed += 1
                processed += 1
                error_message = "Blank certificate number."
                self.database.mark_failed(
                    job_id=job_id,
                    field_name="download_status",
                    remarks=error_message,
                )
                self._emit_error(error_callback, f"Job {job_id}: {error_message}")
                self._emit_progress(progress_callback, processed, total)
                continue

            try:
                pdf_path = self.download_hindi_certificate(
                    page=page,
                    certificate_no=certificate_no,
                    message_callback=message_callback,
                    stop_callback=stop_callback,
                    is_stop_requested=is_stop_requested,
                )

                if pdf_path is None:
                    stopped = True
                    break

                self.database.mark_downloaded(
                    job_id=job_id,
                    pdf_name=pdf_path.name,
                    pdf_path=str(pdf_path),
                )
                downloaded += 1
                self._emit_message(
                    message_callback,
                    f"{certificate_no}: Downloaded successfully",
                )

            except Exception as error:
                if self._should_stop(stop_callback, is_stop_requested):
                    stopped = True
                    break

                failed += 1
                error_message = str(error)
                self.database.mark_failed(
                    job_id=job_id,
                    field_name="download_status",
                    remarks=error_message,
                )
                self._emit_error(error_callback, f"{certificate_no}: {error_message}")
                self._log_error(f"{certificate_no}: {error_message}")

            processed += 1
            self._emit_progress(progress_callback, processed, total)

            if index < total:
                if not self._interruptible_sleep(
                    0.8,
                    stop_callback=stop_callback,
                    is_stop_requested=is_stop_requested,
                ):
                    stopped = True
                    break

        self._emit_current_item(current_item_callback, "")

        return self._build_result(
            total,
            processed,
            downloaded,
            failed,
            skipped,
            stopped,
            started_at,
        )

    def _prepare_portal(self, page, message_callback=None):
        self._emit_message(message_callback, "Preparing Internet certificate portal...")
        try:
            page.goto(HOME_URL, wait_until="domcontentloaded", timeout=30000)
        except Exception as error:
            self._log_warning(f"Initial Home page navigation warning: {error}")

        try:
            current_url = (page.url or "").lower()
        except Exception:
            current_url = ""

        if "login.aspx" in current_url:
            raise RuntimeError("Portal session expired. Please login again.")

    def download_hindi_certificate(
        self,
        page,
        certificate_no,
        message_callback=None,
        stop_callback=None,
        is_stop_requested=None,
    ) -> Optional[Path]:
        certificate_no = str(certificate_no).strip()
        if not certificate_no:
            raise RuntimeError("Blank certificate number.")

        output_file = self.download_dir / f"{certificate_no}.pdf"
        max_attempts = 3
        last_error = None

        for attempt in range(1, max_attempts + 1):
            if self._should_stop(stop_callback, is_stop_requested):
                return None

            try:
                self._emit_message(
                    message_callback,
                    f"{certificate_no}: Attempt {attempt}/{max_attempts}",
                )
                self._load_home_page(page, certificate_no)
                self._fill_certificate_number(page, certificate_no)
                form_data = self.get_form_data(page, certificate_no)

                if self._should_stop(stop_callback, is_stop_requested):
                    return None

                response = page.context.request.post(
                    HOME_URL,
                    form=form_data,
                    headers={
                        "Referer": HOME_URL,
                        "Origin": "https://ts.uppolice.gov.in",
                        "Accept": "*/*",
                    },
                    timeout=90000,
                )

                data = self._validate_response(response)
                self._save_pdf(output_file, data)
                return output_file

            except Exception as error:
                last_error = error
                error_message = str(error)

                if self._is_non_retryable_error(error_message):
                    raise RuntimeError(error_message) from error

                self._log_warning(
                    f"{certificate_no}: Attempt {attempt}/{max_attempts} failed: {error_message}"
                )
                self._emit_message(
                    message_callback,
                    f"{certificate_no}: Attempt {attempt} failed: {error_message}",
                )

                if attempt < max_attempts:
                    delay = attempt * 3
                    self._emit_message(
                        message_callback,
                        f"{certificate_no}: Retrying in {delay} seconds...",
                    )
                    if not self._interruptible_sleep(
                        delay,
                        stop_callback=stop_callback,
                        is_stop_requested=is_stop_requested,
                    ):
                        return None
                    try:
                        page.reload(wait_until="domcontentloaded", timeout=30000)
                    except Exception:
                        pass

        raise RuntimeError(
            f"Download failed after {max_attempts} attempts: {last_error}"
        )

    def _load_home_page(self, page, certificate_no):
        try:
            page.goto(HOME_URL, wait_until="domcontentloaded", timeout=30000)
        except Exception as navigation_error:
            self._log_warning(
                f"{certificate_no}: Home page load warning: {navigation_error}"
            )

        try:
            current_url = (page.url or "").lower()
        except Exception:
            current_url = ""

        if "login.aspx" in current_url:
            raise RuntimeError("Portal session expired. Please login again.")

    @staticmethod
    def _fill_certificate_number(page, certificate_no):
        first_input = page.locator("input[name='txtCHARNUM']").first
        if first_input.count() == 0:
            first_input = page.locator("input[type='text']").nth(0)
        first_input.wait_for(state="visible", timeout=15000)
        first_input.fill("")
        first_input.fill(certificate_no)
        page.wait_for_timeout(400)

    @staticmethod
    def _validate_response(response) -> bytes:
        if not response.ok:
            raise RuntimeError(f"Portal returned HTTP {response.status}")

        headers = response.headers
        content_type = headers.get("content-type", "").lower()
        content_disposition = headers.get("content-disposition", "").lower()
        data = response.body()

        try:
            text_content = data.decode("utf-8", errors="ignore")
        except Exception:
            text_content = ""

        if "Invalid Character Sr Num" in text_content:
            raise RuntimeError("Invalid Character Sr Num")

        try:
            response_url = (response.url or "").lower()
        except Exception:
            response_url = ""

        if "login.aspx" in response_url:
            raise RuntimeError("Portal session expired. Please login again.")

        is_pdf = (
            data[:5] == b"%PDF-"
            or "application/pdf" in content_type
            or ".pdf" in content_disposition
        )
        if not is_pdf:
            raise RuntimeError("Portal did not return PDF data.")
        if len(data) < 5000:
            raise RuntimeError(f"PDF response too small: {len(data)} bytes")
        return data

    @staticmethod
    def _save_pdf(output_file: Path, data: bytes):
        output_file.parent.mkdir(parents=True, exist_ok=True)
        temp_file = output_file.with_suffix(".pdf.part")

        try:
            with open(temp_file, "wb") as file:
                file.write(data)
                file.flush()

            if not temp_file.exists():
                raise RuntimeError("Temporary PDF file was not saved.")
            if temp_file.stat().st_size < 5000:
                raise RuntimeError("Saved PDF is corrupt.")

            temp_file.replace(output_file)

        except Exception:
            try:
                if temp_file.exists():
                    temp_file.unlink()
            except Exception:
                pass
            raise

        if not output_file.exists():
            raise RuntimeError("PDF file was not saved.")
        if output_file.stat().st_size < 5000:
            try:
                output_file.unlink()
            except Exception:
                pass
            raise RuntimeError("Saved PDF is corrupt.")

    def get_form_data(self, page, certificate_no) -> Dict[str, str]:
        def get_value(selector):
            try:
                return page.locator(selector).first.input_value()
            except Exception:
                return ""

        viewstate = get_value("input[name='__VIEWSTATE']")
        viewstate_generator = get_value("input[name='__VIEWSTATEGENERATOR']")
        event_validation = get_value("input[name='__EVENTVALIDATION']")

        if not viewstate:
            raise RuntimeError("__VIEWSTATE not found. Login/session may be expired.")
        if not event_validation:
            raise RuntimeError("__EVENTVALIDATION not found. Login/session may be expired.")

        return {
            "__EVENTTARGET": "",
            "__EVENTARGUMENT": "",
            "__VIEWSTATE": viewstate,
            "__VIEWSTATEGENERATOR": viewstate_generator,
            "__EVENTVALIDATION": event_validation,
            "txtCHARNUM": str(certificate_no),
            "btn": "Download-Hin",
            "txtCHRFORPRINT": "",
        }

    @staticmethod
    def _is_non_retryable_error(message: str) -> bool:
        normalized = str(message).lower()
        return (
            "invalid character sr num" in normalized
            or "session expired" in normalized
            or "__viewstate not found" in normalized
            or "__eventvalidation not found" in normalized
        )

    @staticmethod
    def _build_result(
        total: int,
        processed: int,
        downloaded: int,
        failed: int,
        skipped: int,
        stopped: bool,
        started_at: float,
    ) -> Dict[str, Any]:
        return {
            "total": int(total),
            "processed": int(processed),
            "downloaded": int(downloaded),
            "failed": int(failed),
            "skipped": int(skipped),
            "stopped": bool(stopped),
            "elapsed_seconds": round(time.monotonic() - started_at, 2),
        }

    def close(self):
        self._stop_requested = True