# === File Start: orchestrator.py ===
# workers/orchestrator.py
"""
后台工作者：编排“一键生成”的整个流程。
这个模块调用其他worker模块，按顺序执行任务。
"""
import asyncio
from pathlib import Path

# 项目内部模块
import config
from workers import tts_worker, png_worker, video_worker

def _get_slides_with_notes(presentation) -> list[tuple[int, str]]:
    """从 presentation 对象中提取所有带备注的幻灯片信息。"""
    if not presentation or not presentation.slides:
        return []
    
    slides_data = []
    for idx, slide in enumerate(presentation.slides):
        notes_text = ""
        if slide.has_notes_slide:
            notes_slide = slide.notes_slide
            if notes_slide.notes_placeholder and notes_slide.notes_placeholder.has_text_frame:
                notes_text = notes_slide.notes_placeholder.text_frame.text.strip()
            else:
                # 兼容一些不规范的PPT模板
                for shape in notes_slide.shapes:
                    if shape.is_placeholder and shape.has_text_frame:
                        notes_text = shape.text_frame.text.strip()
                        if notes_text: break
                if not notes_text:
                    for shape in notes_slide.shapes:
                        if shape.has_text_frame:
                            notes_text = shape.text_frame.text.strip()
                            if notes_text: break
        if notes_text:
            slides_data.append((idx, notes_text))
            
    return slides_data


def run_one_click_generation(
    presentation,
    pptx_path: str,
    concurrencies: dict,
    subtitle_config: dict,
    main_thread_executor: callable,
    update_status_callback: callable,
    update_step_progress_callback: callable,
) -> tuple[bool, list[str], str]:
    """
    【此函数在后台线程中启动】
    执行“一键生成”的完整流程。
    
    Returns:
        tuple[bool, list[str], str]: (是否完全成功, [各步骤结果], 最终合并的视频路径)
    """
    all_steps_succeeded = True
    step_results = []
    final_video_path = ""
    total_slides = len(presentation.slides) if presentation else 0

    # --- 步骤 1: 生成所有备注语音和SRT ---
    update_step_progress_callback(1, 4, "生成备注语音/SRT...")
    try:
        slides_with_notes = _get_slides_with_notes(presentation)
        
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        tts_s, tts_f = loop.run_until_complete(
            tts_worker.run_all_slides_to_speech(
                slides_with_notes,
                Path(pptx_path).parent,
                concurrencies.get('tts', config.DEFAULT_TTS_CONCURRENCY),
                update_status_callback, # 子任务的状态更新
                None # 在这里我们不更新主进度条
            )
        )
        loop.close()
        
        res_tts = f"语音/SRT: {tts_s}成功, {tts_f}失败。"
        step_results.append(res_tts)
        # 如果有备注的幻灯片但一个都没成功，则认为此步骤失败
        if tts_f > 0 or (len(slides_with_notes) > 0 and tts_s == 0):
            all_steps_succeeded = False
            
    except Exception as e:
        res_tts = f"语音/SRT: 严重错误 - {e}"
        step_results.append(res_tts)
        all_steps_succeeded = False
    
    # --- 步骤 2: 转换所有幻灯片为PNG ---
    update_step_progress_callback(2, 4, "转换所有幻灯片为PNG...")
    if all_steps_succeeded:
        try:
            png_ok = png_worker.run_full_png_conversion(
                pptx_path,
                total_slides,
                concurrencies.get('png', config.DEFAULT_PNG_CONCURRENCY),
                None, # None表示转换所有幻灯片
                main_thread_executor,
                update_status_callback,
                None, # 不更新主进度条
                is_orchestrated=True
            )
            res_png = f"PNG转换: {'成功' if png_ok else '失败/部分成功'}."
            step_results.append(res_png)
            if not png_ok:
                all_steps_succeeded = False
        except Exception as e:
            res_png = f"PNG转换: 严重错误 - {e}"
            step_results.append(res_png)
            all_steps_succeeded = False
    else:
        step_results.append("PNG转换: 因前序步骤问题跳过.")

    # --- 步骤 3: 合成每张幻灯片的视频 ---
    update_step_progress_callback(3, 4, "合成单个视频...")
    if all_steps_succeeded:
        try:
            # 准备需要处理的幻灯片列表（所有幻灯片）
            slides_to_process = list(range(1, total_slides + 1))
            vid_ok = video_worker.run_create_all_videos(
                slides_to_process,
                pptx_path,
                concurrencies.get('video', config.DEFAULT_VIDEO_CONCURRENCY),
                subtitle_config,
                update_status_callback,
                None # 不更新主进度条
            )
            res_vid = f"单视频合成: {'成功' if vid_ok else '失败/部分成功'}."
            step_results.append(res_vid)
            if not vid_ok:
                all_steps_succeeded = False
        except Exception as e:
            res_vid = f"单视频合成: 严重错误 - {e}"
            step_results.append(res_vid)
            all_steps_succeeded = False
    else:
        step_results.append("单视频合成: 因前序步骤问题跳过.")

    # --- 步骤 4: 合并所有单个视频 ---
    update_step_progress_callback(4, 4, "合并所有视频...")
    if all_steps_succeeded:
        try:
            combine_ok, result_path = video_worker.run_combine_all_videos(
                pptx_path,
                update_status_callback
            )
            res_combine = f"视频合并: {'成功' if combine_ok else '失败'}."
            step_results.append(res_combine)
            if combine_ok:
                final_video_path = result_path
            else:
                all_steps_succeeded = False
        except Exception as e:
            res_combine = f"视频合并: 严重错误 - {e}"
            step_results.append(res_combine)
            all_steps_succeeded = False
    else:
        step_results.append("视频合并: 因前序步骤问题跳过.")
    
    update_step_progress_callback(4, 4, "一键生成流程结束。")

    return all_steps_succeeded, step_results, final_video_path
# === File End: orchestrator.py ===

# === File Start: png_worker.py ===
# workers/png_worker.py
"""
后台工作者：处理从PPTX到PNG的转换。
包含一个特殊的工作流，因为它需要与主线程协作来执行COM操作。
"""
import os
import traceback
import pythoncom
import win32com.client
import fitz  # PyMuPDF
import concurrent.futures
from pathlib import Path
from threading import Event

# 项目内部模块
import config

def _ppt_to_pdf_com_task(pptx_path: str, pdf_path: str) -> tuple[bool, str]:
    """
    【此函数必须在主线程执行】
    使用Windows COM接口将PPTX文件转换为PDF。
    """
    # 检查是否在Windows平台
    if os.name != 'nt':
        return False, "PPT to PDF conversion is only supported on Windows."

    powerpoint, presentation = None, None
    try:
        # 初始化COM库
        pythoncom.CoInitialize()

        powerpoint = win32com.client.DispatchEx("Powerpoint.Application")
        powerpoint.DisplayAlerts = False
        
        abs_pptx_path = str(Path(pptx_path).resolve())
        abs_pdf_path = str(Path(pdf_path).resolve())
        
        presentation = powerpoint.Presentations.Open(abs_pptx_path, WithWindow=False, ReadOnly=True)
        # 32 is the value for ppSaveAsPDF
        presentation.SaveAs(abs_pdf_path, 32)
        
        return True, ""
    except Exception as e:
        error_message = f"PowerPoint COM operation failed: {e}"
        traceback.print_exc()
        return False, error_message
    finally:
        if presentation:
            try:
                presentation.Close()
            except Exception as close_err:
                print(f"Warning: Error closing presentation: {close_err}")
        if powerpoint:
            try:
                powerpoint.Quit()
            except Exception as quit_err:
                print(f"Warning: Error quitting PowerPoint: {quit_err}")
        # 反初始化COM库
        pythoncom.CoUninitialize()


def _convert_single_pdf_page_to_png(
    doc: fitz.Document,
    page_index: int,
    matrix: fitz.Matrix,
    output_dir: Path,
    page_num_for_filename: int
) -> bool:
    """
    【此函数在后台线程池中执行】
    将PDF的单个页面转换为PNG文件。
    """
    try:
        page = doc.load_page(page_index)
        pix = page.get_pixmap(matrix=matrix, colorspace=fitz.csRGB, alpha=False)
        output_png_path = output_dir / f"{page_num_for_filename:03d}.png"
        pix.save(str(output_png_path))
        return True
    except Exception as e:
        print(f"Error converting PDF page {page_num_for_filename} to PNG: {e}")
        traceback.print_exc()
        return False


def _pdf_to_png_task(
    pdf_path: str,
    output_dir: Path,
    concurrency: int,
    specific_slide_index_plus_1: int | None,
    update_status_callback: callable,
    update_progress_callback: callable
) -> tuple[int, str]:
    """
    【此函数在后台主线程中执行】
    使用PyMuPDF将PDF文件转换为PNG图片序列，利用线程池加速。
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    converted_count = 0
    error_messages = []
    
    try:
        doc = fitz.open(pdf_path)
        zoom = config.DPI_FOR_PNG / 72.0
        matrix = fitz.Matrix(zoom, zoom)

        pages_to_process = []
        if specific_slide_index_plus_1 is not None:
            # 单页转换
            if 0 < specific_slide_index_plus_1 <= doc.page_count:
                pages_to_process.append((specific_slide_index_plus_1 - 1, specific_slide_index_plus_1))
            else:
                error_messages.append(f"Requested page {specific_slide_index_plus_1} out of PDF range (1-{doc.page_count}).")
        else:
            # 全部页面转换
            pages_to_process = [(idx, idx + 1) for idx in range(doc.page_count)]
        
        if not pages_to_process and not error_messages:
            error_messages.append("No valid pages to convert.")

        total_tasks = len(pages_to_process)
        if total_tasks > 0:
            with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
                future_to_page_num = {
                    executor.submit(
                        _convert_single_pdf_page_to_png, doc, p_info[0], matrix, output_dir, p_info[1]
                    ): p_info[1] for p_info in pages_to_process
                }

                for i, future in enumerate(concurrent.futures.as_completed(future_to_page_num)):
                    page_num = future_to_page_num[future]
                    try:
                        if future.result():
                            converted_count += 1
                        else:
                            error_messages.append(f"Failed to convert page {page_num}.")
                    except Exception as exc:
                        error_msg = f"Thread error for page {page_num}: {exc}"
                        print(error_msg)
                        traceback.print_exc()
                        error_messages.append(error_msg)
                    
                    if specific_slide_index_plus_1 is None and update_progress_callback:
                        update_status_callback(f"PNG (并发): {i + 1}/{total_tasks} (页 {page_num})")
                        update_progress_callback(i + 1)

        doc.close()

    except Exception as e:
        error_msg = f"Failed to open or process PDF '{pdf_path}': {e}"
        print(error_msg)
        traceback.print_exc()
        error_messages.append(error_msg)

    final_error_summary = "; ".join(error_messages)
    return converted_count, final_error_summary


def run_full_png_conversion(
    pptx_path: str,
    total_slides: int,
    concurrency: int,
    specific_slide_index_plus_1: int | None,
    main_thread_executor: callable,
    update_status_callback: callable,
    update_progress_callback: callable,
    is_orchestrated: bool = False
) -> bool:
    """
    【此函数在后台线程中启动】
    执行从PPTX到PNG的完整转换流程。
    """
    base_output_dir = Path(pptx_path).parent
    output_image_dir = base_output_dir / config.IMAGE_OUTPUT_SUBDIR
    output_image_dir.mkdir(parents=True, exist_ok=True)
    temp_pdf_path = output_image_dir / config.PDF_TEMP_FILENAME
    
    is_all_slides = specific_slide_index_plus_1 is None

    # --- 步骤 1: PPTX -> PDF (通过主线程执行COM操作) ---
    status_prefix = "步骤 1/2: " if not is_orchestrated else "PNG转换: "
    update_status_callback(status_prefix + "PPTX转PDF (请求主线程)...")

    # 使用事件和结果元组在线程间同步
    com_event = Event()
    com_result = [False, ""]

    def com_task_wrapper():
        success, error = _ppt_to_pdf_com_task(pptx_path, str(temp_pdf_path))
        com_result[0] = success
        com_result[1] = error
        com_event.set() # 通知后台线程COM任务已完成

    main_thread_executor(com_task_wrapper)
    com_event.wait() # 后台线程在此等待，直到主线程完成COM任务

    pdf_success, pdf_error = com_result
    
    if not pdf_success:
        update_status_callback(f"PPTX转PDF失败: {pdf_error[:100]}...")
        if temp_pdf_path.exists():
            os.remove(temp_pdf_path)
        return False

    # --- 步骤 2: PDF -> PNG (在后台线程池中执行) ---
    status_prefix_png = "步骤 2/2: " if not is_orchestrated else "PNG转换: "
    update_status_callback(status_prefix_png + f"PDF转PNG (并发 {concurrency})...")
    
    if is_all_slides and update_progress_callback:
        update_progress_callback(0, total_slides) # 重置进度条

    png_converted_count, png_error_summary = _pdf_to_png_task(
        str(temp_pdf_path),
        output_image_dir,
        concurrency,
        specific_slide_index_plus_1,
        update_status_callback,
        update_progress_callback
    )

    # --- 清理和报告 ---
    if temp_pdf_path.exists():
        try:
            os.remove(temp_pdf_path)
        except OSError as e:
            print(f"Warning: Failed to delete temporary PDF '{temp_pdf_path}': {e}")
            
    if png_error_summary:
        update_status_callback(f"PDF转PNG部分失败: {png_error_summary[:100]}...")

    # 判断最终成功与否
    if is_all_slides:
        final_success = (png_converted_count == total_slides and total_slides > 0 and not png_error_summary)
    else:
        final_success = (png_converted_count == 1 and not png_error_summary)

    return final_success
# === File End: png_worker.py ===

# === File Start: tts_worker.py ===
# workers/tts_worker.py
"""
后台工作者：处理文本转语音(TTS)和生成SRT字幕文件。
这个模块完全独立于UI，通过回调函数与主应用通信。
"""
import asyncio
import re
import traceback
from pathlib import Path

# 第三方库
import edge_tts

# 项目内部模块
import config
from utils import format_time_srt

async def convert_slide_to_speech_async(
    slide_idx: int,
    notes_text: str,
    base_dir: Path,
    update_status_callback: callable
) -> bool:
    """
    为单个幻灯片将备注文本转换为语音(MP3)和SRT字幕文件。

    Args:
        slide_idx (int): 幻灯片的索引 (从0开始)。
        notes_text (str): 幻灯片的备注文本。
        base_dir (Path): PPTX文件所在的目录。
        update_status_callback (callable): 用于更新状态栏的回调函数。

    Returns:
        bool: 转换是否成功。
    """
    output_audio_dir = base_dir / config.AUDIO_OUTPUT_SUBDIR
    output_subtitles_dir = base_dir / config.SUBTITLES_OUTPUT_SUBDIR
    
    stem = f"{slide_idx + 1:03d}"
    output_audio_filepath = output_audio_dir / f"{stem}.mp3"
    output_srt_filepath = output_subtitles_dir / f"{stem}.srt"

    # 如果没有备注文本，清理旧文件并报告成功
    if not notes_text.strip():
        for f in [output_audio_filepath, output_srt_filepath]:
            if f.exists():
                try:
                    f.unlink()
                    print(f"幻灯片 {slide_idx + 1}: 无备注，已删除旧文件 {f.name}。")
                except OSError as e:
                    print(f"删除旧文件 {f.name} 失败: {e}")
        return True

    try:
        output_audio_dir.mkdir(parents=True, exist_ok=True)
        output_subtitles_dir.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        print(f"错误: 创建输出目录失败 (幻灯片 {slide_idx + 1}): {e}")
        traceback.print_exc()
        return False

    try:
        # 使用 edge-tts 生成音频并获取词语边界信息
        voice = "zh-CN-YunxiNeural"
        communicate = edge_tts.Communicate(notes_text, voice)
        word_boundaries = []
        with open(output_audio_filepath, "wb") as file:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    file.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    word_boundaries.append(chunk)

        if not word_boundaries:
            print(f"警告: 未能从 edge-tts 获取任何词语时间戳 (幻灯片 {slide_idx + 1})。音频可能已生成，但无法创建SRT。")
            return True # 音频文件已创建，所以任务算部分成功

        # --- 使用精巧的算法构建保留原始格式的SRT字幕 ---
        # 1. 按用户输入的换行符分割原始文本
        manual_lines = [line.strip() for line in notes_text.strip().splitlines() if line.strip()]

        # 2. 遍历每一行，匹配词语时间戳，生成SRT块
        srt_blocks = []
        current_word_idx_in_stream = 0
        
        for srt_line_num, manual_line_text in enumerate(manual_lines, 1):
            # 用于匹配的干净文本（无标点和空格）
            clean_manual_line = re.sub(r'[^\w\s]', '', manual_line_text).replace(" ", "")
            
            line_start_time = -1
            line_end_time = -1
            words_in_this_line_count = 0
            
            # 临时词语流，用于匹配
            temp_word_stream = ""
            search_start_idx = current_word_idx_in_stream

            while search_start_idx < len(word_boundaries):
                word_info = word_boundaries[search_start_idx]
                word_text_cleaned = re.sub(r'[^\w\s]', '', word_info['text']).replace(" ", "")
                
                # 检查下一个词是否属于当前手动行
                if clean_manual_line.startswith(temp_word_stream + word_text_cleaned):
                    temp_word_stream += word_text_cleaned
                    
                    if line_start_time == -1:
                        line_start_time = word_info['offset'] # 记录本行第一个词的开始时间
                    
                    line_end_time = word_info['offset'] + word_info['duration'] # 更新本行的结束时间
                    words_in_this_line_count += 1
                    search_start_idx += 1
                else:
                    # 这个词属于下一行了，中断循环
                    break

            if words_in_this_line_count > 0:
                start_s = line_start_time / 10**7
                end_s = line_end_time / 10**7
                
                # 使用原始的、带标点的行文本来构建SRT块
                srt_blocks.append(
                    f"{srt_line_num}\n"
                    f"{format_time_srt(start_s)} --> {format_time_srt(end_s)}\n"
                    f"{manual_line_text}\n"
                )
                current_word_idx_in_stream += words_in_this_line_count

        # 3. 写入SRT文件
        if srt_blocks:
            srt_content = "\n".join(srt_blocks)
            with open(output_srt_filepath, "w", encoding="utf-8") as srt_file:
                srt_file.write(srt_content)
            print(f"自定义SRT文件已为幻灯片 {slide_idx + 1} 创建: {output_srt_filepath.name}")
        else:
            print(f"警告: 未能为幻灯片 {slide_idx + 1} 生成任何SRT块。")

        return True

    except Exception as e:
        error_msg = f"错误: TTS/SRT生成失败 (幻灯片 {slide_idx + 1}): {e}"
        print(error_msg)
        traceback.print_exc()
        # 使用回调通知UI
        if update_status_callback:
            update_status_callback(f"幻灯片 {slide_idx + 1} TTS失败: {e}")
        return False


async def run_all_slides_to_speech(
    slides_with_notes: list[tuple[int, str]],
    base_dir: Path,
    concurrency_limit: int,
    update_status_callback: callable,
    update_progress_callback: callable,
) -> tuple[int, int]:
    """
    并发处理所有幻灯片的备注，生成语音和SRT文件。

    Args:
        slides_with_notes (list): [(slide_idx, notes_text), ...]
        base_dir (Path): PPTX文件所在目录。
        concurrency_limit (int): 并发任务数。
        update_status_callback (callable): 更新状态栏的回调。
        update_progress_callback (callable): 更新进度条的回调。

    Returns:
        tuple[int, int]: (成功数量, 失败数量)
    """
    total_slides = len(slides_with_notes)
    if total_slides == 0:
        return 0, 0
        
    success_count = 0
    failure_count = 0
    
    semaphore = asyncio.Semaphore(concurrency_limit)
    tasks = []

    async def convert_with_semaphore(slide_idx: int, notes_text: str):
        nonlocal success_count, failure_count
        async with semaphore:
            if update_status_callback:
                update_status_callback(f"TTS/SRT (并发): 处理幻灯片 {slide_idx + 1}/{total_slides}...")
            
            if await convert_slide_to_speech_async(slide_idx, notes_text, base_dir, update_status_callback):
                success_count += 1
            else:
                failure_count += 1
            
            if update_progress_callback:
                update_progress_callback(success_count + failure_count)
            
            await asyncio.sleep(0.05) # 短暂休眠，防止任务过于密集

    for idx, notes in slides_with_notes:
        tasks.append(convert_with_semaphore(idx, notes))
    
    await asyncio.gather(*tasks)

    return success_count, failure_count
# === File End: tts_worker.py ===

# === File Start: video_worker.py ===
# workers/video_worker.py
"""
后台工作者：使用 FFmpeg 处理所有视频合成和合并任务。
"""
import os
import shutil
import subprocess
import traceback
from pathlib import Path
import concurrent.futures
import re
# 项目内部模块
import config

def _create_single_slide_video_task(
    slide_num: int,
    pptx_dir: Path,
    subtitle_config: dict,
    update_status_callback: callable
) -> str:
    """
    【此函数在后台线程池中执行】
    使用 FFmpeg 为单个幻灯片合成视频。
    
    Args:
        slide_num (int): 幻灯片编号 (从1开始)。
        pptx_dir (Path): PPTX文件所在目录。
        subtitle_config (dict): 字幕相关配置。
        update_status_callback (callable): 更新状态回调。

    Returns:
        str: 任务结果状态码 ('success', 'skipped_png', 'skipped_mp3', 'ffmpeg_error', etc.)
    """
    audio_dir = pptx_dir / config.AUDIO_OUTPUT_SUBDIR
    png_dir = pptx_dir / config.IMAGE_OUTPUT_SUBDIR
    video_out_dir = pptx_dir / config.VIDEO_OUTPUT_SUBDIR
    subtitles_out_dir = pptx_dir / config.SUBTITLES_OUTPUT_SUBDIR
    video_out_dir.mkdir(parents=True, exist_ok=True)

    stem = f"{slide_num:03d}"
    png_file = png_dir / f"{stem}.png"
    mp3_file = audio_dir / f"{stem}.mp3"
    srt_file = subtitles_out_dir / f"{stem}.srt"
    out_mp4_file = video_out_dir / f"{stem}.mp4"
    temp_base_video_file = video_out_dir / f"{stem}_base_temp.mp4"
    temp_wav_file = audio_dir / f"{stem}_temp_for_sync.wav"

    # 检查输入文件是否存在
    if not png_file.exists():
        print(f"⚠ 幻灯片 {slide_num}: 缺少图片文件 {png_file.name}，跳过视频合成。")
        return "skipped_png"
    if not mp3_file.exists():
        print(f"⚠ 幻灯片 {slide_num}: 缺少音频文件 {mp3_file.name}，跳过视频合成。")
        return "skipped_mp3"

    try:
        # --- 步骤 1: (可选但推荐) MP3 -> WAV，解决音画同步问题 ---
        audio_input_for_video = mp3_file
        try:
            if temp_wav_file.exists(): temp_wav_file.unlink()
            convert_to_wav_cmd = [
                "ffmpeg", "-y", "-i", str(mp3_file), "-vn", "-acodec", "pcm_s16le", 
                "-ar", "44100", "-ac", "2", str(temp_wav_file)
            ]
            subprocess.run(convert_to_wav_cmd, check=True, capture_output=True, text=True, encoding='utf-8', errors='replace')
            audio_input_for_video = temp_wav_file
            print(f"ℹ 幻灯片 {slide_num}: MP3已成功转换为WAV用于同步。")
        except Exception:
            print(f"警告: MP3转WAV失败 (幻灯片 {slide_num})，将使用原始MP3，可能存在微小音画延迟。")

        # --- 步骤 2: 合成无字幕的基础视频 ---
        w_res, h_res = config.FFMPEG_TARGET_RES
        ffmpeg_base_cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", str(png_file),
            "-i", str(audio_input_for_video),
            "-vf", f"scale={w_res}:{h_res}:force_original_aspect_ratio=decrease,pad={w_res}:{h_res}:(ow-iw)/2:(oh-ih)/2,setsar=1",
            "-c:v", "libx264", "-preset", config.FFMPEG_VIDEO_PRESET, "-crf", str(config.FFMPEG_CRF),
            "-tune", "stillimage", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", config.FFMPEG_AUDIO_BITRATE,
            "-shortest", str(temp_base_video_file)
        ]
        subprocess.run(ffmpeg_base_cmd, check=True, capture_output=True, text=True, encoding='utf-8', errors='replace')

        # --- 步骤 3: 如果需要，烧录SRT字幕 ---
        subtitles_added = False
        if subtitle_config.get("enabled") and srt_file.exists():
            print(f"ℹ 幻灯片 {slide_num}: 尝试使用FFmpeg烧录SRT字幕...")
            
            # 构建ASS样式的字幕滤镜参数
            primary_color_bgr = subtitle_config['color'][5:7] + subtitle_config['color'][3:5] + subtitle_config['color'][1:3]
            stroke_color_bgr = config.DEFAULT_SUBTITLE_STROKE_COLOR[5:7] + config.DEFAULT_SUBTITLE_STROKE_COLOR[3:5] + config.DEFAULT_SUBTITLE_STROKE_COLOR[1:3]
            margin_v = int(h_res * config.DEFAULT_SUBTITLE_MARGIN_BOTTOM_PERCENT)

            style_args = [
                f"FontName={Path(subtitle_config['font_path']).stem if subtitle_config.get('font_path') else 'SimHei'}",
                f"FontSize={config.FFMPEG_SUBTITLE_FONT_SIZE_PT}",
                f"PrimaryColour=&H00{primary_color_bgr}",
                "BorderStyle=3", # 描边效果
                f"BackColour=&H00{stroke_color_bgr}",
                f"Outline={config.DEFAULT_SUBTITLE_STROKE_WIDTH}",
                "Shadow=0",
                "Alignment=2", # 底部居中
                f"MarginV={margin_v}",
            ]
            
            # FFmpeg需要转义Windows路径中的冒号
            srt_path_escaped = str(srt_file.resolve()).replace('\\', '/').replace(':', '\\:')
            
            ffmpeg_subs_cmd = [
                "ffmpeg", "-y", "-i", str(temp_base_video_file),
                "-vf", f"subtitles='{srt_path_escaped}':force_style='{','.join(style_args)}'",
                "-c:a", "copy", str(out_mp4_file)
            ]
            try:
                subprocess.run(ffmpeg_subs_cmd, check=True, capture_output=True, text=True, encoding='utf-8', errors='replace')
                subtitles_added = True
            except subprocess.CalledProcessError as e:
                err_msg = e.stderr.strip() if e.stderr else "未知FFmpeg错误 (SRT burn-in)"
                print(f"FFmpeg SRT字幕烧录失败 (幻灯片 {slide_num}):\n{err_msg}");
        
        # --- 步骤 4: 文件收尾 ---
        if subtitles_added:
            # 带字幕的视频已经生成在 out_mp4_file
            print(f"✅ 幻灯片 {slide_num}: 带字幕视频生成成功。")
        else:
            # 将无字幕的基础视频重命名为最终文件
            if out_mp4_file.exists(): out_mp4_file.unlink()
            shutil.move(str(temp_base_video_file), str(out_mp4_file))
            print(f"✅ 幻灯片 {slide_num}: 无字幕视频生成成功。")
        
        return "success"
        
    except subprocess.CalledProcessError as e:
        err_msg = e.stderr.strip() if e.stderr else f"未知FFmpeg错误"
        print(f"FFmpeg视频合成失败 (幻灯片 {slide_num}):\n{err_msg}");
        return "ffmpeg_error"
    except FileNotFoundError:
        print("FFmpeg未找到。请确保已正确安装并配置路径。")
        return "ffmpeg_not_found"
    except Exception as e:
        print(f"视频合成线程出现未知异常 (幻灯片 {slide_num}): {e}")
        traceback.print_exc()
        return "unknown_error"
    finally:
        # 清理临时文件
        if temp_base_video_file.exists(): temp_base_video_file.unlink(missing_ok=True)
        if temp_wav_file.exists(): temp_wav_file.unlink(missing_ok=True)


def run_create_all_videos(
    slides_info: list[int],
    pptx_path: str,
    concurrency: int,
    subtitle_config: dict,
    update_status_callback: callable,
    update_progress_callback: callable,
) -> bool:
    """
    【此函数在后台线程中启动】
    并发为所有幻灯片创建视频。
    """
    pptx_dir = Path(pptx_path).parent
    total_tasks = len(slides_info)
    if total_tasks == 0:
        return True

    if update_progress_callback:
        update_progress_callback(0, total_tasks)

    created_count, error_count, skipped_count = 0, 0, 0
    ffmpeg_found = True

    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
        future_to_slide_num = {
            executor.submit(
                _create_single_slide_video_task, slide_num, pptx_dir, subtitle_config, update_status_callback
            ): slide_num for slide_num in slides_info
        }

        for i, future in enumerate(concurrent.futures.as_completed(future_to_slide_num)):
            slide_num = future_to_slide_num[future]
            update_status_callback(f"视频合成 (并发): {i + 1}/{total_tasks} (幻灯片 {slide_num})")
            
            try:
                result = future.result()
                if result == "success":
                    created_count += 1
                elif result.startswith("skipped"):
                    skipped_count += 1
                elif result == "ffmpeg_not_found":
                    ffmpeg_found = False
                    error_count = total_tasks # 如果ffmpeg找不到，所有任务都算失败
                    break
                else:
                    error_count += 1
            except Exception as exc:
                print(f"视频合成线程池任务异常 (幻灯片 {slide_num}): {exc}")
                traceback.print_exc()
                error_count += 1
            
            if update_progress_callback:
                update_progress_callback(i + 1)
    
    if not ffmpeg_found:
        update_status_callback("FFmpeg未找到，视频合成中止。")
        return False

    final_message = f"视频合成: {created_count}成功, {error_count}失败, {skipped_count}跳过。"
    update_status_callback(final_message)

    # 只要没有错误，就认为整体成功（跳过是预期行为）
    return error_count == 0


def run_combine_all_videos(pptx_path_str: str, update_status_callback: callable) -> tuple[bool, str]:
    """
    【此函数在后台线程中启动】
    合并所有单个生成的视频。
    """
    pptx_path = Path(pptx_path_str)
    pptx_dir = pptx_path.parent
    video_input_dir = pptx_dir / config.VIDEO_OUTPUT_SUBDIR
    output_filename = f"{pptx_path.stem}_combined_video.mp4"
    output_combined_video_path = pptx_dir / output_filename
    list_file_path = video_input_dir / config.FFMPEG_CONCAT_LIST_FILENAME

    if not video_input_dir.is_dir():
        return False, f"视频目录 '{config.VIDEO_OUTPUT_SUBDIR}' 不存在。"

    # 查找所有非临时的mp4文件并排序
    mp4_files = sorted(
        [f for f in video_input_dir.glob("*.mp4")
         if not f.name.endswith("_base_temp.mp4") and f.name != output_filename],
        key=lambda p: int(re.search(r'(\d+)', p.stem).group(1)) if re.search(r'(\d+)', p.stem) else 0
    )

    if not mp4_files:
        return True, "没有找到可合并的视频文件。"
    
    if len(mp4_files) == 1:
        # 只有一个视频，直接重命名
        source_file = mp4_files[0]
        if source_file.resolve() != output_combined_video_path.resolve():
            shutil.move(str(source_file), str(output_combined_video_path))
        msg = f"单个视频已处理为 '{output_filename}'。"
        update_status_callback(msg)
        return True, str(output_combined_video_path)

    update_status_callback(f"准备合并 {len(mp4_files)} 个视频...")

    try:
        # 创建ffmpeg需要的列表文件
        with open(list_file_path, "w", encoding="utf-8") as f:
            for video_file in mp4_files:
                f.write(f"file '{video_file.resolve().as_posix()}'\n")

        update_status_callback("正在使用FFmpeg进行合并...")
        
        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file_path),
            "-c", "copy", str(output_combined_video_path)
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True, encoding='utf-8', errors='replace')
        
        msg = f"视频已成功合并为: '{output_filename}'"
        update_status_callback(msg)
        return True, str(output_combined_video_path)

    except Exception as e:
        err_msg = str(e)
        if isinstance(e, subprocess.CalledProcessError):
            err_msg = e.stderr.strip() if e.stderr else "未知FFmpeg错误"
        full_err = f"FFmpeg合并失败: {err_msg}"
        print(full_err)
        traceback.print_exc()
        update_status_callback("视频合并失败。")
        return False, ""
    finally:
        if list_file_path.exists():
            list_file_path.unlink(missing_ok=True)
# === File End: video_worker.py ===

