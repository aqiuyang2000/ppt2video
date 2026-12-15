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