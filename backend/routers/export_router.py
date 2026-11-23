"""导出模块 API：面试安排包导出"""

import io
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from sqlalchemy.orm import Session, joinedload
from database import get_db
from models import User, Position, Candidate
from dependencies import get_current_user, require_hr, get_hr_positions
from routers.candidate_router import _build_download_filename, _check_position_access

router = APIRouter(prefix="/api/export", tags=["导出"])


class HrExportRequest(BaseModel):
    candidate_ids: list[int]
    include_resumes: bool = True


@router.post("/positions/{pid}/interview-package")
def export_interview_package(
    pid: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    position = db.query(Position).filter(Position.id == pid).first()
    _check_position_access(position, current_user, db)

    # 获取所有通过的候选人
    approved = (
        db.query(Candidate)
        .filter(Candidate.position_id == pid, Candidate.status == "approved")
        .order_by(Candidate.ability_score.desc())
        .all()
    )

    if not approved:
        raise HTTPException(status_code=400, detail="该岗位暂无通过的候选人")

    # 创建Excel
    wb = Workbook()
    ws = wb.active
    ws.title = "面试安排表"

    # 样式
    header_font = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="2B5797", end_color="2B5797", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell_font = Font(name="微软雅黑", size=10)
    cell_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    # 校招候选人带编号，仅当本次导出存在编号时才加该列，避免社招岗位多出空列
    has_candidate_no = any(c.candidate_no for c in approved)
    headers = ["序号"]
    col_widths = [6]
    if has_candidate_no:
        headers.append("编号")
        col_widths.append(16)
    headers += ["候选人姓名", "一面面试官", "二面面试官", "三面面试官"]
    col_widths += [14, 14, 14, 14]

    for col_idx, (header, width) in enumerate(zip(headers, col_widths), 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = thin_border
        ws.column_dimensions[cell.column_letter].width = width

    # 填充数据
    for row_idx, c in enumerate(approved, 2):
        row_data = [row_idx - 1]
        if has_candidate_no:
            row_data.append(c.candidate_no or "")
        row_data += [
            c.name,
            c.interviewer_round1 or "",
            c.interviewer_round2 or "",
            c.interviewer_round3 or "",
        ]
        for col_idx, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.font = cell_font
            cell.alignment = cell_alignment
            cell.border = thin_border

    # 保存Excel到内存
    excel_buf = io.BytesIO()
    wb.save(excel_buf)
    excel_buf.seek(0)

    # 创建ZIP包
    date_str = datetime.now().strftime("%Y%m%d")
    folder_name = f"面试安排_{position.title}_{date_str}"

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{folder_name}/面试安排表.xlsx", excel_buf.getvalue())
        for c in approved:
            file_path = Path(c.resume_file_path)
            if file_path.exists():
                suffix = file_path.suffix
                resume_name = _build_download_filename(c, suffix)
                arc_name = f"{folder_name}/简历/{resume_name}"
                zf.write(file_path, arc_name)

    # 导出成功后，将这些候选人状态标记为 exported
    for c in approved:
        c.status = "exported"
        c.interview_status = "待跟进面试"
        c.interview_status_updated_at = datetime.now(timezone(timedelta(hours=8)))
        c.reviewed_at = datetime.now(timezone.utc)
    db.commit()

    zip_buf.seek(0)

    encoded_name = quote(f"{folder_name}.zip")
    return StreamingResponse(
        zip_buf,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}"},
    )


@router.post("/hr/interview-list")
def hr_export_interview_list(
    req: HrExportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hr),
):
    """HR导出面试安排表（支持跨岗位）"""
    if not req.candidate_ids:
        raise HTTPException(status_code=400, detail="请选择候选人")

    pos_ids = get_hr_positions(db, current_user)
    if pos_ids is not None and not pos_ids:
        raise HTTPException(status_code=403, detail="无权访问任何岗位")

    # 获取候选人
    query = (
        db.query(Candidate)
        .options(joinedload(Candidate.position))
        .filter(
            Candidate.id.in_(req.candidate_ids),
            Candidate.status == "exported",
        )
    )
    if pos_ids is not None:
        query = query.filter(Candidate.position_id.in_(pos_ids))
    candidates = query.all()

    if not candidates:
        raise HTTPException(status_code=404, detail="未找到有效的候选人")

    # 按岗位分组
    from collections import defaultdict
    by_position = defaultdict(list)
    for c in candidates:
        by_position[c.position_id].append(c)

    # 创建Excel
    wb = Workbook()
    ws = wb.active
    ws.title = "面试安排总表"

    # 样式
    header_font = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="2B5797", end_color="2B5797", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell_font = Font(name="微软雅黑", size=10)
    cell_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    # 校招候选人带编号，仅当本次导出存在编号时才加该列
    has_candidate_no = any(c.candidate_no for c in candidates)
    headers = ["序号"]
    col_widths = [6]
    if has_candidate_no:
        headers.append("编号")
        col_widths.append(16)
    headers += ["姓名", "面试岗位", "一面面试官", "二面面试官", "三面面试官"]
    col_widths += [12, 20, 14, 14, 14]

    for col_idx, (header, width) in enumerate(zip(headers, col_widths), 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = thin_border
        ws.column_dimensions[cell.column_letter].width = width

    # 填充数据
    row_idx = 2
    for c in candidates:
        pos = c.position
        row_data = [row_idx - 1]
        if has_candidate_no:
            row_data.append(c.candidate_no or "")
        row_data += [
            c.name,
            pos.title if pos else "",
            c.interviewer_round1 or "",
            c.interviewer_round2 or "",
            c.interviewer_round3 or "",
        ]
        for col_idx, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.font = cell_font
            cell.alignment = cell_alignment
            cell.border = thin_border
        row_idx += 1

    # 保存Excel到内存
    excel_buf = io.BytesIO()
    wb.save(excel_buf)
    excel_buf.seek(0)

    # 如果需要包含简历，创建ZIP包
    if req.include_resumes:
        date_str = datetime.now().strftime("%Y%m%d")
        folder_name = f"面试安排_{date_str}"

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(f"{folder_name}/面试安排表.xlsx", excel_buf.getvalue())
            for c in candidates:
                file_path = Path(c.resume_file_path)
                if file_path.exists():
                    suffix = file_path.suffix
                    resume_name = _build_download_filename(c, suffix)
                    arc_name = f"{folder_name}/简历/{resume_name}"
                    zf.write(file_path, arc_name)

        zip_buf.seek(0)
        encoded_name = quote(f"{folder_name}.zip")
        return StreamingResponse(
            zip_buf,
            media_type="application/zip",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}"},
        )
    else:
        # 只返回Excel文件
        encoded_name = quote("面试安排表.xlsx")
        return StreamingResponse(
            excel_buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_name}"},
        )
