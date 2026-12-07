"""
Query Synthesizer & Unified Context Payload Service
Author: AI Coding Tutor Team (Day 10 Sprint)
Description:
    Tổng hợp dữ liệu đa phương thức (Văn bản câu hỏi, File mã nguồn, Ảnh chụp màn hình lỗi/code)
    thành:
    1. Câu truy vấn Vector cốt lõi (Core Search Query) ngắn gọn, súc tích, tránh pha loãng cosine.
    2. Tự động nhận diện ngôn ngữ lập trình chủ đạo (Python, C/C++, Java, JavaScript...).
    3. Trích xuất thông báo lỗi & Traceback tổng hợp.
    4. Tích hợp RAGService tìm kiếm Top-K chunks tài liệu giáo trình sát nhất.
    5. Đóng gói Unified Context Payload chuẩn bị nạp thẳng vào LLM Socratic Tutor.
"""

import os
import re
import logging
from typing import List, Dict, Any, Optional, Tuple, Union
from app.services.file_extractor import file_extractor
from app.services.image_extractor import image_extractor
from app.services.rag_service import rag_service

logger = logging.getLogger("QuerySynthesizer")

# Mẫu Regex bắt lỗi phổ biến trong lập trình
ERROR_PATTERNS = [
    # Python Traceback và Exceptions
    r"([A-Za-z]+(?:Error|Exception|Warning):\s+[^\n]+)",
    # C/C++ và System runtime errors
    r"(Segmentation fault(?:\s*\(core dumped\))?)",
    r"(core dumped)",
    r"(double free or corruption[^\n]*)",
    r"(stack smashing detected[^\n]*)",
    r"(Stack overflow[^\n]*)",
    r"(out of memory[^\n]*)",
    r"(Access violation[^\n]*)",
    # Compiler / Linker errors (gcc, g++, clang, msvc)
    r"(error:\s+[^\n]+)",
    r"(fatal error:\s+[^\n]+)",
    r"(undefined reference to\s+[^\n]+)",
    # Java / General exceptions
    r"(Exception in thread [^\n]+)",
    r"(NullPointerException[^\n]*)",
    r"(ArrayIndexOutOfBoundsException[^\n]*)",
]

# Từ khóa nhận diện ngôn ngữ trong câu hỏi
LANGUAGE_KEYWORDS = {
    "python": [r"\bpython\b", r"\bpy\b", r"\bpep\s*8\b", r"\bpytest\b", r"\bpip\b", r"\bdjango\b", r"\bfastapi\b", r"\bflask\b"],
    "cpp": [r"\bc\+\+\b", r"\bcpp\b", r"\bcon trỏ\b", r"\bpointer\b", r"\bvector\b", r"\bcout\b", r"\bcin\b", r"\bsegmentation fault\b", r"\bmalloc\b", r"\bfree\b"],
    "c": [r"\blập trình c\b", r"\bngôn ngữ c\b", r"\bfile c\b", r"\bstdio\.h\b", r"\bstdlib\.h\b"],
    "java": [r"\bjava\b", r"\bjvm\b", r"\bspring\b", r"\bpublic static void main\b"],
    "javascript": [r"\bjavascript\b", r"\bjs\b", r"\btypescript\b", r"\bts\b", r"\bnode\.?js\b", r"\breact\b"],
    "sql": [r"\bsql\b", r"\bselect\b", r"\bdatabase\b", r"\bpostgres\b", r"\bmysql\b"],
}


# Các mẫu tin nhắn xã giao / chào hỏi thuần túy không cần tra cứu giáo trình RAG
CHITCHAT_EXACT_REGEX = re.compile(
    r"^(?:"
    r"(?:alo|alô|hi|hello|hey|yo|hế lô|helo)(?:\s+(?:alo|alô|thầy|cô|bạn|ad|admin|bot|trợ giảng|ơi|ạ|nhé|nha))*|"
    r"(?:xin\s+)?chào(?:\s+(?:thầy|cô|bạn|ad|admin|bot|trợ giảng|buổi sáng|buổi chiều|buổi tối|ạ|nhé|nha))*|"
    r"(?:dạ\s+|vâng\s+)?(?:thầy|cô|bạn|ad|admin|bot)\s+ơi(?:\s+ạ)?|"
    r"(?:dạ|vâng|ok|oke|okie|okay|ừ|uh|ừm|ờ|được rồi|rõ rồi|hiểu rồi|biết rồi)(?:\s+(?:thầy|cô|bạn|ad|bot|ạ|nhé|nha))*|"
    r"(?:(?:dạ|vâng|ok|oke|okie|okay|ừ|uh|ừm|ờ)\s+)*(?:em\s+|mình\s+)?(?:cảm ơn|cám ơn|thank|thanks|thank you|tks|ty)(?:\s+(?:thầy|cô|bạn|ad|admin|bot|nhiều|rất nhiều|lắm|ạ|nhé|nha))*|"
    r"(?:tạm biệt|bye|goodbye|bye bye|hẹn gặp lại)(?:\s+(?:thầy|cô|bạn|nhé|nha|ạ))*|"
    r"(?:bạn|thầy|bot|hệ thống)\s+(?:là ai|tên gì|tên là gì|làm được gì|có khỏe không)|"
    r"(?:có ai ở đó không|có ở đây không|alooo+|hihi+|haha+|hehe+|kkk+|test|testing|test thử)"
    r")$",
    re.IGNORECASE,
)

# Các mẫu thoại tự nhiên phổ biến (xác nhận đã hiểu, xin phép hỏi, nhờ hỗ trợ chung, cảm thán ngắn)
CHITCHAT_NATURAL_REGEX = re.compile(
    r"^(?:"
    r"(?:(?:dạ|vâng|à|ờ|ừ|ok|oke|okie|okay|rồi)\s+)*(?:(?:em|mình|tớ|tui|con)\s+)?(?:đã\s+)?(?:hiểu|rõ|biết|nắm)\s+(?:rồi|hết rồi|lắm rồi|sơ sơ rồi|được rồi|cảm ơn)(?:\s+(?:thầy|cô|bạn|ad|admin|bot|ơi|ạ|nhé|nha|nhiều))*|"
    r"(?:(?:dạ|vâng|alo|xin chào|chào)\s+)*(?:(?:thầy|cô|bạn|ad|admin|bot|trợ giảng)(?:\s+ơi)?\s+)?(?:(?:em|mình|tớ|tui)\s+)?(?:(?:muốn|cho(?:\s+em|\s+mình|\s+tớ|\s+tui)?|xin)\s+)?(?:hỏi\s+(?:xíu|chút|tí|chút xíu|một chút|một xíu|cái này|chuyện này)|giúp\s+(?:em|mình|tớ|tui)|cứu\s+(?:em|mình)|hỗ trợ\s+(?:em|mình))(?:\s+(?:với|được không|được ko|dc ko|nhé|nha|ạ))*|"
    r"(?:(?:hôm nay|tự nhiên|giờ|trời ơi|ui)\s+)*(?:(?:em|mình|tớ|tui)\s+)?(?:(?:thấy|cảm thấy|đang)\s+)?(?:hơi\s+|rất\s+|quá\s+)?(?:rối|bí|mệt|nản|chán|lú|hoang mang|khó quá|nhức đầu)(?:\s+(?:quá|lắm|thật|vậy|thầy|cô|bạn|ơi|ạ|luôn))*|"
    r"(?:(?:hay|tuyệt|tuyệt vời|xịn|giỏi|chuẩn|đỉnh|ổn|dễ hiểu|thông minh)\s*(?:quá|ghê|lắm|rồi|thật|thầy ơi|bạn ơi|ạ|nhỉ|nha)?)+|"
    r"(?:(?:dạ|vâng|ok|oke|ừ)\s+)+(?:thầy|cô|bạn|ơi|ạ|nhé|nha)+"
    r")$",
    re.IGNORECASE,
)

# Từ khóa tín hiệu kỹ thuật: nếu xuất hiện thì LUÔN bật RAG
TECHNICAL_SIGNAL_REGEX = re.compile(
    r"(```|\.[a-z0-9]{1,5}\b|==|!=|<=|>=|->|=>|\(\)|"
    r"\b(?:python|py|cpp|c\+\+|java|javascript|js|typescript|ts|sql|html|css|oop|pep\s*8|pep8|"
    r"big[-\s]*o|list|tuple|dict|set|array|mảng|stack|queue|deque|tree|cây|bst|avl|graph|đồ thị|"
    r"sort|quicksort|mergesort|search|binary|hash|linked|node|pointer|con trỏ|recursion|đệ quy|"
    r"loop|vòng lặp|for|while|if|elif|else|def|class|object|struct|import|return|yield|lambda|"
    r"try|except|finally|raise|assert|with\s+open|open\(|sqlite3?|collections|itertools|typing|"
    r"defaultdict|enumerate|zip\(|map\(|filter\(|any\(|mutable|immutable|mro|typevar|generic|closure|legb|"
    r"async|await|thread|process|api|http|json|xml|yaml|csv|database|db|chromadb|rag|git|docker|"
    r"error|exception|traceback|bug|debug|syntax|logic|runtime|compile|biên dịch|memory|bộ nhớ|"
    r"hàm|biến|kiểu dữ liệu|thuật toán|algorithm|code|mã nguồn|lỗi|sai|tối ưu|độ phức tạp|"
    r"sắp xếp|tìm kiếm|ngăn xếp|hàng đợi|chuỗi|tệp|ngoại lệ|bảng băm|quy hoạch động|chia để trị|quay lui|tham lam|ma trận|"
    r"kế thừa|đa hình|đóng gói|trừu tượng|test\s*case|fibonacci|decorator|generator|chương trình|memoization)\b)",
    re.IGNORECASE,
)


class QuerySynthesizer:
    """
    Bộ tổng hợp ngữ cảnh đa phương thức và sinh truy vấn RAG tối ưu.
    """

    def __init__(self):
        self.max_search_query_chars = 250

    def is_chitchat_or_non_technical(
        self,
        prompt: str = "",
        files_data: Optional[List[Dict[str, Any]]] = None,
        images_data: Optional[List[Dict[str, Any]]] = None
    ) -> bool:
        """
        Adaptive RAG Gate: xác định tin nhắn có phải chào hỏi / xã giao thuần túy không.
        - Nếu có file code hoặc ảnh đính kèm: luôn trả về False (luôn bật RAG).
        - Nếu có lỗi hoặc từ khóa kỹ thuật: luôn trả về False (luôn bật RAG).
        - Chỉ trả về True cho tin nhắn rỗng hoặc chào hỏi/cảm ơn/xã giao thuần túy.
        """
        if files_data or images_data:
            return False

        clean = (prompt or "").strip()
        if not clean:
            return True

        if self.extract_consolidated_errors(clean) or self.detect_programming_language(clean):
            return False

        if TECHNICAL_SIGNAL_REGEX.search(clean):
            return False

        normalized = re.sub(r"[^\w\sàáảãạăắằẳẵặâấầẩẫậđèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵ]", " ", clean.lower())
        normalized = re.sub(r"\s+", " ", normalized).strip()
        if not normalized:
            return True

        if CHITCHAT_EXACT_REGEX.match(normalized) or CHITCHAT_NATURAL_REGEX.match(normalized):
            return True

        # Tin nhắn chỉ gồm 1 token quá ngắn (< 3 ký tự) và không phải thuật ngữ lập trình
        if " " not in normalized and len(normalized) <= 2 and normalized not in {"c", "go", "io", "ai", "dp", "ui", "os", "db"}:
            return True

        return False

    def extract_consolidated_errors(
        self,
        prompt: str = "",
        files_data: Optional[List[Dict[str, Any]]] = None,
        images_data: Optional[List[Dict[str, Any]]] = None
    ) -> List[str]:
        """
        Quét và trích xuất tất cả các thông báo lỗi, exception, traceback xuất hiện trong prompt, code hoặc ảnh OCR.
        """
        detected_errors: List[str] = []
        seen = set()

        def _add_error(err: str):
            clean_err = err.strip()
            if clean_err and clean_err.lower() not in seen:
                seen.add(clean_err.lower())
                detected_errors.append(clean_err)

        # 1. Trích xuất từ ảnh OCR (đã được image_extractor nhận diện)
        if images_data:
            for img in images_data:
                # Nếu image_extractor đã phân tích detected_errors
                for err in img.get("detected_errors", []):
                    _add_error(err)
                
                # Quét thêm trong extracted_text
                ocr_text = img.get("extracted_text", "")
                if ocr_text:
                    for pattern in ERROR_PATTERNS:
                        matches = re.findall(pattern, ocr_text, flags=re.IGNORECASE)
                        for m in matches:
                            _add_error(m)

        # 2. Quét trong prompt của người dùng
        if prompt:
            for pattern in ERROR_PATTERNS:
                matches = re.findall(pattern, prompt, flags=re.IGNORECASE)
                for m in matches:
                    _add_error(m)

        # 3. Quét trong nội dung các file code đính kèm (nếu file chứa log hoặc comment lỗi)
        if files_data:
            for f in files_data:
                raw_code = f.get("raw_content", "")
                if raw_code:
                    for pattern in ERROR_PATTERNS:
                        matches = re.findall(pattern, raw_code, flags=re.IGNORECASE)
                        for m in matches:
                            _add_error(m)

        return detected_errors

    def detect_programming_language(
        self,
        prompt: str = "",
        files_data: Optional[List[Dict[str, Any]]] = None,
        images_data: Optional[List[Dict[str, Any]]] = None
    ) -> Optional[str]:
        """
        Tự động nhận diện ngôn ngữ lập trình chủ đạo từ File extensions, Image OCR code blocks hoặc Prompt text.
        """
        # Ưu tiên 1: Lấy từ file mã nguồn đính kèm
        if files_data:
            for f in files_data:
                lang = f.get("language")
                if lang and lang != "text":
                    return lang.lower()

        # Ưu tiên 2: Lấy từ code blocks trích xuất từ ảnh OCR
        if images_data:
            for img in images_data:
                code_blocks = img.get("code_blocks", [])
                for block in code_blocks:
                    lang = block.get("language")
                    if lang and lang not in ("text", "", "plain"):
                        return lang.lower()

        # Ưu tiên 3: Quét từ khóa trong prompt của sinh viên
        if prompt:
            prompt_lower = prompt.lower()
            for lang, patterns in LANGUAGE_KEYWORDS.items():
                for pat in patterns:
                    if re.search(pat, prompt_lower):
                        return lang

        # Mặc định: None (cho phép RAG tìm trên toàn bộ kho tri thức)
        return None

    def extract_core_search_query(
        self,
        prompt: str = "",
        files_data: Optional[List[Dict[str, Any]]] = None,
        images_data: Optional[List[Dict[str, Any]]] = None
    ) -> str:
        """
        Trích xuất câu truy vấn tìm kiếm Vector DB cốt lõi (Search Query).
        Nguyên tắc SOTA:
        - Tuyệt đối KHÔNG đưa toàn bộ 500 dòng code vào vector query vì sẽ làm loãng cosine similarity.
        - Tập trung vào: Ý định câu hỏi cốt lõi + Tên lỗi / Loại ngoại lệ cụ thể + Khái niệm thuật toán.
        - Giới hạn độ dài tối đa (max 250 ký tự) để embedding model biểu diễn chính xác nhất.
        """
        clean_prompt = prompt.strip() if prompt else ""
        errors = self.extract_consolidated_errors(clean_prompt, files_data, images_data)

        # Loại bỏ các đoạn code dài trong prompt nếu người dùng paste trực tiếp vào chat
        clean_prompt_no_code = re.sub(r"```[\s\S]*?```", "", clean_prompt).strip()
        # Loại bỏ các dòng trống liên tiếp
        clean_prompt_no_code = re.sub(r"\s+", " ", clean_prompt_no_code)

        query_components: List[str] = []

        # Tình huống 1: Người dùng có đặt câu hỏi
        if clean_prompt_no_code:
            # Lọc bỏ các từ đệm chào hỏi không mang nghĩa kỹ thuật
            filtered_prompt = re.sub(
                r"^(?:(?:dạ|vâng|alo|hi|hello)\s+)*(?:chào\s+(?:thầy|cô|bạn|bot|trợ giảng)(?:\s+ạ)?|(?:thầy|cô|bạn|ad)\s+ơi|(?:cho\s+(?:em|mình)\s+hỏi|giúp\s+(?:em|mình)(?:\s+với)?))(?:[,\s]+(?:cho\s+(?:em|mình)\s+hỏi|giúp\s+(?:em|mình)(?:\s+với)?|ạ))?[,\s]*",
                "",
                clean_prompt_no_code,
                flags=re.IGNORECASE
            ).strip()

            # Lấy câu hỏi chính (tối đa 150 ký tự đầu)
            if filtered_prompt:
                query_components.append(filtered_prompt[:150])

        # Tình huống 2: Có lỗi cụ thể phát hiện được
        if errors:
            # Lấy tối đa 2 lỗi tiêu biểu nhất
            error_str = " | ".join(errors[:2])
            # Nếu chưa có trong query components thì thêm vào
            if not any(error_str.lower() in comp.lower() for comp in query_components):
                query_components.append(f"Lỗi {error_str}")

        # Tình huống 3: Không có prompt, chỉ có file hoặc ảnh
        if not query_components:
            if images_data:
                # Lấy tên file hoặc 100 ký tự đầu trích xuất được từ ảnh
                img = images_data[0]
                ocr_snippet = img.get("extracted_text", "").strip()[:100]
                if ocr_snippet:
                    # Lấy dòng đầu tiên không trống
                    first_line = [l.strip() for l in ocr_snippet.splitlines() if l.strip()]
                    query_components.append(first_line[0] if first_line else "Lỗi hiển thị màn hình lập trình")
                else:
                    query_components.append(f"Xử lý lỗi ảnh chụp {img.get('filename', 'màn hình')}")
            elif files_data:
                f = files_data[0]
                lang = f.get("language", "mã nguồn")
                query_components.append(f"Tối ưu và phân tích cấu trúc {lang} trong file {f.get('filename', 'code')}")
            else:
                query_components.append("Khái niệm lập trình và tối ưu thuật toán")

        # Ghép các thành phần và cắt tỉa
        unified_query = " - ".join(query_components).strip()
        if len(unified_query) > self.max_search_query_chars:
            unified_query = unified_query[:self.max_search_query_chars].rsplit(" ", 1)[0]

        return unified_query

    def build_unified_payload(
        self,
        prompt: str = "",
        files_data: Optional[List[Dict[str, Any]]] = None,
        images_data: Optional[List[Dict[str, Any]]] = None,
        rag_chunks: Optional[List[Dict[str, Any]]] = None,
        detected_language: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Ghép toàn bộ đầu vào thành Unified Context Payload hoàn chỉnh theo cấu trúc chuẩn giáo trình.
        """
        files_data = files_data or []
        images_data = images_data or []
        rag_chunks = rag_chunks or []

        search_query = self.extract_core_search_query(prompt, files_data, images_data)
        lang = detected_language or self.detect_programming_language(prompt, files_data, images_data)
        errors = self.extract_consolidated_errors(prompt, files_data, images_data)

        # Xây dựng các phân đoạn Markdown cho LLM Prompt
        sections: List[str] = []

        # 1. CÂU HỎI CỦA SINH VIÊN
        if prompt.strip():
            sections.append(f"### [CÂU HỎI CỦA SINH VIÊN]\n{prompt.strip()}\n")
        else:
            sections.append("### [CÂU HỎI CỦA SINH VIÊN]\n(Sinh viên không nhập câu hỏi bằng chữ, gửi trực tiếp tệp mã nguồn hoặc ảnh chụp lỗi)\n")

        # 2. THÔNG BÁO LỖI PHÁT HIỆN ĐƯỢC
        if errors:
            sections.append("### [THÔNG BÁO LỖI PHÁT HIỆN ĐƯỢC]")
            for idx, err in enumerate(errors, 1):
                sections.append(f"- Lỗi {idx}: `{err}`")
            sections.append("")

        # 3. MÃ NGUỒN TỪ FILE ĐÍNH KÈM
        if files_data:
            sections.append("### [MÃ NGUỒN TỪ FILE ĐÍNH KÈM]")
            for f in files_data:
                if f.get("formatted_markdown"):
                    sections.append(f["formatted_markdown"])
                else:
                    sections.append(f"\n#### File: `{f.get('filename')}`\n```{f.get('language', '')}\n{f.get('raw_content', '')}\n```\n")

        # 4. THÔNG TIN TRÍCH XUẤT TỪ ẢNH CHỤP MÀN HÌNH (VISION OCR)
        if images_data:
            sections.append("### [THÔNG TIN TRÍCH XUẤT TỪ ẢNH CHỤP MÀN HÌNH]")
            for img in images_data:
                if img.get("formatted_markdown"):
                    sections.append(img["formatted_markdown"])
                else:
                    sections.append(f"\n#### Ảnh: `{img.get('filename')}`\n```text\n{img.get('extracted_text', '')}\n```\n")

        # 5. TÀI LIỆU GIÁO TRÌNH CHÍNH THỐNG TỪ RAG
        if rag_chunks:
            rag_markdown = rag_service.format_rag_context_for_prompt(rag_chunks)
            if rag_markdown:
                sections.append(rag_markdown)
        else:
            sections.append("### [TÀI LIỆU GIÁO TRÌNH CHÍNH THỐNG TỪ RAG]\n(Không tìm thấy đoạn trích dẫn giáo trình cụ thể khớp với truy vấn)\n")

        unified_markdown = "\n".join(sections).strip()

        return {
            "search_query": search_query,
            "detected_language": lang,
            "detected_errors": errors,
            "user_prompt": prompt,
            "files_summary": [
                {
                    "filename": f.get("filename"),
                    "language": f.get("language"),
                    "lines": f.get("line_count"),
                    "size_bytes": f.get("file_size_bytes")
                }
                for f in files_data
            ],
            "images_summary": [
                {
                    "filename": img.get("filename"),
                    "mime_type": img.get("mime_type"),
                    "code_blocks_count": len(img.get("code_blocks", [])),
                    "errors_count": len(img.get("detected_errors", []))
                }
                for img in images_data
            ],
            "rag_chunks": rag_chunks,
            "unified_context": unified_markdown,
            "total_context_chars": len(unified_markdown)
        }

    async def synthesize_and_retrieve(
        self,
        prompt: str = "",
        code_files: Optional[List[Union[Dict[str, Any], Tuple[bytes, str]]]] = None,
        image_files: Optional[List[Union[Dict[str, Any], Tuple[bytes, str, str]]]] = None,
        rag_top_k: int = 4,
        language_filter: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Luồng end-to-end trọn gói của Day 10:
        1. Xử lý bóc tách các file code (nếu truyền dạng raw bytes/filename).
        2. Xử lý OCR các ảnh chụp màn hình (nếu truyền dạng raw bytes/filename/mime).
        3. Rút trích Search Query & Nhận diện ngôn ngữ.
        4. Tìm kiếm tri thức liên quan từ RAGService (Dual-collection RRF).
        5. Đóng gói Unified Context Payload sẵn sàng cho Day 11 Tutor Engine.
        """
        # 1. Chuẩn hóa files mã nguồn
        processed_files: List[Dict[str, Any]] = []
        if code_files:
            for item in code_files:
                if isinstance(item, dict):
                    processed_files.append(item)
                elif isinstance(item, tuple) and len(item) == 2:
                    content_bytes, fname = item
                    ext_res = file_extractor.extract_file(content_bytes, fname)
                    processed_files.append(ext_res)

        # 2. Chuẩn hóa ảnh chụp
        processed_images: List[Dict[str, Any]] = []
        if image_files:
            for item in image_files:
                if isinstance(item, dict):
                    processed_images.append(item)
                elif isinstance(item, tuple) and len(item) >= 2:
                    img_bytes = item[0]
                    fname = item[1]
                    mime = item[2] if len(item) > 2 else "image/png"
                    ocr_res = await image_extractor.extract_image(img_bytes, fname, mime)
                    processed_images.append(ocr_res)

        # 3. Tạo search query và nhận diện ngôn ngữ
        is_chitchat = self.is_chitchat_or_non_technical(prompt, processed_files, processed_images)
        search_query = "" if is_chitchat else self.extract_core_search_query(prompt, processed_files, processed_images)
        detected_lang = language_filter or self.detect_programming_language(prompt, processed_files, processed_images)

        # 4. Tìm kiếm tri thức từ RAGService (Adaptive RAG: bỏ qua khi là xã giao thuần túy)
        if is_chitchat:
            logger.info("Adaptive RAG Gate: Tin nhắn xã giao/chào hỏi -> Bỏ qua truy vấn RAG.")
            rag_chunks = []
        else:
            logger.info(f"RAG Search Query: '{search_query}' (Language: {detected_lang}, Top-K: {rag_top_k})")
            rag_chunks = rag_service.search(
                query=search_query,
                language=detected_lang,
                top_k=rag_top_k
            )

        # 5. Đóng gói Unified Context Payload
        payload = self.build_unified_payload(
            prompt=prompt,
            files_data=processed_files,
            images_data=processed_images,
            rag_chunks=rag_chunks,
            detected_language=detected_lang
        )

        return payload


# Singleton instance toàn cục
query_synthesizer = QuerySynthesizer()
