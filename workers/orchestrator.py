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