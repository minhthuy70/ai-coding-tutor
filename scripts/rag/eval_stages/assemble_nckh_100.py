# -*- coding: utf-8 -*-
"""
Assemble 100 curated, anti-leakage, verbatim-span-grounded NCKH benchmark queries
mapped 1-to-1 to the 100 documents in ds_cleaned_100.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

EVAL_DIR = Path(__file__).resolve().parent
BASE_DIR = EVAL_DIR.parents[2]
sys.path.insert(0, str(EVAL_DIR))

import build_nckh_benchmark as b

CORPUS_DIR = BASE_DIR / "data" / "kaggle_chunking_eval" / "ds_cleaned_100"
OUT_PATH = BASE_DIR / "data" / "kaggle_chunking_eval" / "ds_eval_100" / "eval_queries_100_nckh.json"
AUDIT_PATH = BASE_DIR / "data" / "kaggle_chunking_eval" / "ds_eval_100" / "nckh_benchmark_audit.json"

OVERRIDES: Dict[int, int] = {
    17: 4,
    25: 2,
    56: 3,
    59: 4,
    64: 1,
    70: 2,
    72: 5,
    73: 3,
    78: 3,
    88: 2,
    89: 1,
    97: 4,
}

# idx -> (category, query, gold_key_facts)
CURATED_100: Dict[int, Tuple[str, str, List[str]]] = {
    0: ("concept", "Why is adding an integer to a string like 3 + 'hi' flagged as a static semantic error even if syntax parses?", ["Arithmetic between int and str fails static semantics", "Expression 3.2*5 is valid while 'I are hungry' illustrates static semantic mismatch"]),
    1: ("debugging", "How can nested conditional branches in an adventure game trap execution inside a repeated screen loop?", ["Deeply nested if <exit right> branches revisit the same woods_background", "Missing exit conditions prevent reaching exit_background"]),
    2: ("concept", "How do positive and negative bracket positions work when accessing characters in a 3-letter string?", ["Positive positions start at index 0 up to length-1", "Negative index -1 accesses the last character while out-of-range positions raise an error"]),
    3: ("code_example", "How do you define and invoke a documented function checking parity with modulo arithmetic?", ["Function is_even(i) includes a docstring describing input/output", "Uses i % 2 == 0 to return boolean True/False"]),
    4: ("concept", "What operations work on tuples—such as slicing and concatenation—and why does item assignment fail?", ["Tuples use parentheses, support indexing, slicing, and + concatenation", "Attempting t[1] = 4 raises an error because tuples are immutable"]),
    5: ("code_example", "How does a 2D Coordinate class initialize x/y attributes and compute Euclidean distance to another instance?", ["__init__ stores self.x and self.y coordinates", "distance(self, other) computes sqrt((self.x-other.x)**2 + (self.y-other.y)**2)"]),
    6: ("code_example", "What methods and formatting logic implement item value, calories, density, and string output in class Food?", ["Stores name, value, and calories with getValue and getCost getters", "__str__ formats name, value, and calories inside angle brackets"]),
    7: ("code_example", "How does a memo dictionary prevent redundant recursive calls and handle cache misses when computing Fibonacci?", ["Tries returning cached memo[n] first and catches KeyError on cache miss", "Computes fastFib(n-1)+fastFib(n-2) and stores result in memo[n]"]),
    8: ("code_example", "How do you simulate rolling a fair 6-sided die repeatedly and collect outcomes into a text sequence?", ["rollDie() selects randomly from 1..6 via random.choice", "testRoll loops n times appending str(rollDie()) to result"]),
    9: ("code_example", "How is the normal distribution probability density equation implemented and sampled over [-4, 4] for plotting?", ["gaussian(x, mu, sigma) computes factor1 * factor2 exponential density", "Iterates x from -4 to 4 in steps of 0.05 appending y values for pylab.plot"]),
    10: ("code_example", "How can you generate 100,000 samples from uniform, Gaussian, and exponential RNGs to plot separate histograms?", ["Draws 100000 samples using random.random, random.gauss(0,1), and random.expovariate(0.5)", "Creates separate pylab figures and calls makeHist for each distribution"]),
    11: ("code_example", "How does mean squared error compare linear versus quadratic polynomial fits on observed data?", ["aveMeanSquareError sums squared residuals over len(data) and averages", "Quadratic model shows lower MSE (~1524) than linear model (~9372)"]),
    12: ("debugging", "Why should k-means raise a ValueError if a centroid gets zero assigned points across multiple random restarts?", ["kmeans checks len(c) == 0 on clusters and raises ValueError('Empty Cluster')", "trykmeans runs numTrials repetitions and picks lowest dissimilarity"]),
    13: ("concept", "Why do we drop one indicator column when encoding mutually exclusive cabin classes as binary ML features?", ["Collinear indicators c1+c2+c3=1 are linearly dependent", "Omitting c1 leaves [1,0] for class 2, [0,1] for class 3, and [0,0] for class 1"]),
    14: ("code_example", "How can Monte Carlo simulation estimate the chance that a single community records at least 143 cases over three years?", ["Distributes 3*36000 random cases across 1000 communities per trial", "Counts trials where locs[111] >= 143 to estimate collision probability"]),
    15: ("code_example", "What maintenance difference exists between for-range and while-loop list element incrementers?", ["increment_for iterates over range(len(seq)) automatically", "increment_while requires manually initializing and incrementing counter k"]),
    16: ("debugging", "How do nested caller-callee invocations appear inside a Python Traceback when an error crashes execution?", ["Nested calls function_1 -> function_2 -> function_3 unwind in the Traceback call stack", "Crashes display each active frame line leading to the failure"]),
    17: ("concept", "What is the purpose of a class invariant versus per-method specifications when designing an abstract type?", ["A class invariant states conditions maintained true after every method call", "Method specifications make operations on the type values precise"]),
    18: ("code_example", "How does a subclass reuse its parent constructor via super() instead of duplicating initialization logic?", ["Calls super().__init__(n, d) to delegate shared setup", "Avoids repeating Employee initialization code in derived classes"]),
    19: ("concept", "What numeric invariant must the denominator satisfy in a rational Fraction class?", ["Fraction represents n/d with integer numerator", "Denominator invariant requires an integer strictly greater than 0"]),
    20: ("debugging", "What subtle pitfall occurs when inspecting __annotations__ on an empty subclass in Python 3.9 and older?", ["Derived without its own annotations resolves Base.__annotations__", "Inspecting Derived.__annotations__ unexpectedly returns parent annotations"]),
    21: ("code_example", "How do custom classes store sortable attributes and expose readable tuple formatting via __repr__?", ["Student.__init__ assigns name, grade, and age attributes", "__repr__ formats repr((self.name, self.grade, self.age))"]),
    22: ("debugging", "Why does accessing Derived.__annotations__ in Python 3.10 yield the parent dictionary when Derived declares no hints?", ["Subclass pass inherits parent Base.__annotations__ attribute lookup", "Does not isolate an empty dictionary for Derived"]),
    23: ("concept", "How should responsibilities be divided across classes when structuring a large object-oriented application?", ["Break the program into distinct classes with dedicated roles", "Start with a main orchestrator class like MainApp that delegates work"]),
    24: ("concept", "In what ways does Python provide stronger structure and type safety than shell scripts or C?", ["Offers richer high-level built-in types like flexible arrays and dicts than shell/batch scripts", "Provides substantially more runtime error checking than C"]),
    25: ("concept", "Where is the CPython 3.12 binary typically located on Unix and how does PATH enable running it directly?", ["Usually installed at /usr/local/bin/python3.12", "Adding /usr/local/bin to Unix shell search path lets users invoke python3.12 directly"]),
    26: ("debugging", "What happens in Python interactive mode if you reference an identifier before assigning any value to it?", ["Variables store expressions like width*height=900 once assigned", "Evaluating an undefined variable raises an error"]),
    27: ("debugging", "Why does adjacent string concatenation trigger SyntaxError when mixing a variable or repeated expression with a literal?", ["Adjacent concatenation only works between two literal strings", "Writing prefix 'thon' or ('un'*3) 'ium' raises SyntaxError"]),
    28: ("concept", "How do lists differ from strings in terms of mutability after creation?", ["Lists can be concatenated with + like strings", "Unlike immutable strings, lists are mutable so their contents can be modified in place"]),
    29: ("code_example", "How do match/case statements map HTTP status numbers to messages with a default fallback branch?", ["match status compares literal integers like 400, 404, 418", "Wildcard case _ handles unmatched status codes"]),
    30: ("code_example", "How does a function print all Fibonacci numbers strictly below an upper bound using tuple unpacking?", ["fib(n) updates a, b = b, a+b inside a while a < n loop", "Prints each term separated by spaces until n is reached"]),
    31: ("concept", "How do slash / and asterisk * markers separate positional-only, standard, and keyword-only parameters in def?", ["Parameters before / are positional-only", "Parameters between / and * accept positional or keyword; after * are keyword-only"]),
    32: ("code_example", "How are multi-line docstrings formatted inside functions and retrieved at runtime via .__doc__?", ["Multi-line triple-quoted docstrings describe function purpose", "Printing fn.__doc__ inspects the stored documentation string"]),
    33: ("code_example", "What dual helper functions are commonly placed inside a standalone Fibonacci module for printing versus returning sequences?", ["fib(n) prints terms less than n directly", "fib2(n) builds and returns a Python list of Fibonacci terms"]),
    34: ("concept", "How can you append a custom module folder at runtime and inspect symbols exported by a module?", ["sys.path.append adds new directories to module search path", "dir() returns a sorted list of string names defined by a module"]),
    35: ("debugging", "What lookup sequence does 'from package import item' follow and when does Python raise ImportError?", ["First checks whether item is defined inside the package namespace", "If absent, tries loading it as a submodule and raises ImportError if both fail"]),
    36: ("code_example", "How does the '=' specifier inside an f-string simplify print-based debugging of multiple variables?", ["Putting = after an expression prints expression text, '=', and its repr value", "Example f'{bugs=} {count=}' displays variable names alongside values"]),
    37: ("debugging", "Which exception occurs when invoking f.read() after calling f.close() or leaving a with-block?", ["Once a file is closed via with or f.close(), subsequent I/O fails", "Python raises ValueError: I/O operation on closed file"]),
    38: ("debugging", "How do except clauses interact with exception class inheritance when catching base versus derived error types?", ["Listing a base class in except catches instances of that class and subclasses", "Listing a derived class does NOT catch instances of its base classes"]),
    39: ("code_example", "How do local, nonlocal, and global declarations alter where variable assignments write inside nested functions?", ["Plain assignment binds inside local scope without modifying enclosing spam", "nonlocal updates the enclosing function binding while global modifies module scope"]),
    40: ("concept", "How can attributes, methods, and docstrings be accessed directly on a class object like MyClass?", ["MyClass.i accesses class integer attribute and can be reassigned", "MyClass.f returns the function object and __doc__ returns the class docstring"]),
    41: ("code_example", "How do you subclass threading.Thread to compress a file asynchronously and block the main thread until finished?", ["Subclass overrides run() to write a ZipFile in background", "Calling start() launches thread while join() waits for completion"]),
    42: ("code_example", "Why is collections.deque preferred over plain lists when implementing a FIFO breadth-first search queue?", ["deque supports efficient append() and popleft() queue operations", "Used to pop unsearched frontier nodes and enqueue neighbor moves"]),
    43: ("concept", "How can you confirm inside Python that an activated virtual environment isolated its package search path?", ["Activating venv modifies prompt and python binary path", "Inspecting sys.path shows the virtual environment site-packages directory"]),
    44: ("concept", "What consistency property links numeric __repr__()/__str__() output back to numeric constructors?", ["String representations produce valid numeric literals", "Passing them to the class constructor recreates the original numeric value"]),
    45: ("concept", "What range of values can a bytes object hold and how is it converted back into readable text?", ["Bytes stores immutable 8-bit integers in 0 <= x < 256", "Can be built with b'...' or bytes() and converted to strings via .decode()"]),
    46: ("concept", "How does attribute retrieval transform classmethod and staticmethod objects stored inside a class namespace?", ["Class attribute lookup converts classmethod into a bound method with __self__=C", "Retrieving staticmethod unwraps the underlying callable instead of raw descriptor"]),
    47: ("debugging", "In type-annotated inheritance hierarchies, what dictionary does Derived.__annotations__ yield when Derived adds no fields?", ["Empty subclass Derived inherits Base.__annotations__", "Inspecting Derived.__annotations__ returns parent Base annotations"]),
    48: ("code_example", "How does a three-level call chain (baz calling bar calling foo) demonstrate cumulative time profiling?", ["foo loops n times accumulating a sum", "bar invokes foo and baz invokes bar under __main__ for profiler call graphs"]),
    49: ("code_example", "How can binary search with bisect map numeric test scores onto letter grades via threshold breakpoints?", ["bisect(breakpoints, score) locates insertion index in O(log n)", "Maps score thresholds [60,70,80,90] directly to 'FDCBA' grade characters"]),
    50: ("table_or_comparison", "Làm sao lọc ra các dòng trong DataFrame Pandas thỏa điều kiện giá trị ở một cột lớn hơn ngưỡng?", ["Sử dụng boolean indexing dạng df1[df1.Y > 10]", "Chỉ giữ lại các hàng có cột Y > 10 như dòng 1, 2 và 4"]),
    51: ("code_example", "Trong OOP Python, làm cách nào nạp chồng toán tử so sánh nhỏ hơn và tùy biến chuỗi khi in đối tượng Person?", ["Định nghĩa __lt__(self, other) so sánh thuộc tính age", "Cài đặt __str__(self) trả về chuỗi mô tả tên và tuổi"]),
    52: ("code_example", "Làm thế nào gắn hàm xử lý sự kiện khi người dùng nhấn nút tk.Button trong Tkinter và hiện hộp thoại thông báo?", ["Truyền callback qua tham số command=onClick vào tk.Button", "Dùng tkinter.messagebox.showinfo hiển thị hộp thoại"]),
    53: ("table_or_comparison", "Các tiền tố nào dùng để biểu diễn số nguyên hệ nhị phân, bát phân và thập lục phân trong Python?", ["0b/0B đại diện cho hệ cơ số 2 (nhị phân)", "0o/0O cho hệ cơ số 8 và 0x/0X cho hệ cơ số 16"]),
    54: ("code_example", "Làm sao tạo vòng lặp chờ nhập đúng mật khẩu mới thoát ra bằng cấu trúc while True?", ["Dùng while True để lặp liên tục nhận input từ người dùng", "Kiểm tra điều kiện khớp mật khẩu và gọi break để dừng vòng lặp"]),
    55: ("code_example", "Giải thuật Euclid tính GCD giữa hai số nguyên theo hướng đệ quy có điểm dừng cơ sở và biểu thức gọi lại nào?", ["Trường hợp cơ sở khi b == 0 thì trả về a", "Bước đệ quy gọi gcd(b, a % b)"]),
    56: ("concept", "Python quy ước đánh vị trí các ký tự trong một chuỗi bắt đầu từ số mấy và có hỗ trợ đếm ngược từ cuối không?", ["Chỉ số dương bắt đầu đánh từ 0", "Hỗ trợ chỉ số âm (negative index) để truy cập ngược từ cuối chuỗi"]),
    57: ("code_example", "Cách chuyển toàn bộ tập khóa, tập giá trị và các cặp key-value của dictionary thành list để duyệt là gì?", ["Gọi .keys() lấy khóa, .values() lấy giá trị, .items() lấy cặp tuple", "Bọc bằng list(...) để ép kiểu sang danh sách"]),
    58: ("concept", "Vì sao kiểu tập hợp set không cho phép chứa phần tử kiểu list nhưng lại chấp nhận tuple, str hay int?", ["Set yêu cầu phần tử bất biến (immutable)", "List có thể thay đổi giá trị (mutable) nên không hợp lệ làm phần tử của set"]),
    59: ("code_example", "Cách viết tiêu chí key để hàm sort sắp thứ tự các phần tử dựa vào tổng từng chữ số ra sao?", ["Định nghĩa hàm sumDigit cộng dồn n % 10 rồi chia nguyên n //= 10", "Truyền hàm làm tham số key cho cơ chế Custom sort"]),
    60: ("code_example", "Cú pháp khởi tạo ma trận 2 chiều n hàng m cột bằng list comprehension và nhập giá trị từng hàng ra sao?", ["Dùng [[0 for _ in range(m)] for _ in range(n)] tránh tham chiếu chung", "Đọc từng dòng qua list(map(int, input().split())) và in theo 2 vòng lặp lồng nhau"]),
    61: ("code_example", "Vì sao kiểm tra số nguyên tố chỉ cần duyệt tới căn bậc hai math.isqrt(n) thay vì duyệt hết tới n-1?", ["Vòng lặp 2..n có độ phức tạp tuyến tính O(n)", "Rút gọn cận trên thành math.isqrt(n) + 1 giảm xuống O(sqrt(n))"]),
    62: ("concept", "Khi giải bài toán tính tổng 1 đến n bằng đệ quy với giới hạn n <= 1000, cần lưu ý ràng buộc gì?", ["Yêu cầu cài đặt hàm đệ quy thay vì chỉ dùng công thức n*(n+1)/2", "Kiểm tra miền giá trị đầu vào 0 <= n <= 1000"]),
    63: ("debugging", "Khi hàm nhận tham số mặc định số lần lặp là 1 và thực hiện phép nhân chuỗi, kết quả xuất ra cho lệnh gọi thiếu tham số là gì?", ["Gọi say('Hello') dùng giá trị mặc định times=1 nên in 1 lần", "Gọi say('World', 5) nhân chuỗi 5 lần liên tiếp không dấu cách"]),
    64: ("concept", "So với các ngôn ngữ truyền thống như Pascal hay C, Python mang lại lợi thế gì về cú pháp cho người mới học?", ["Ngôn ngữ bậc cao có mức độ phức tạp thấp hơn Pascal/C", "Cú pháp gọn, dễ đọc viết dù đôi lúc gây phiền khi quản lý dự án lớn"]),
    65: ("concept", "Trong IDE lập trình, cần vào mục nào của Settings để tăng kích thước phông chữ giúp dễ quan sát mã nguồn?", ["Mở giao diện Settings rồi chọn mục Editor -> Font", "Điều chỉnh tham số Size (ví dụ lên 30)"]),
    66: ("debugging", "Khi cộng một biến int giá trị 5 với một biến float giá trị 5.0 thì kết quả thu được mang kiểu gì?", ["Python tự động ép kiểu mở rộng khi cộng int và float", "Kết quả c = 10.0 thuộc kiểu số thực float"]),
    67: ("debugging", "Trong chuỗi câu lệnh rẽ nhánh if/elif kiểm tra phần tử dictionary, chương trình sẽ xử lý theo nhánh nào khi có điều kiện thỏa sớm?", ["Kiểm tra từ trên xuống: d['a'] > 0 sai nên xuống elif d['b'] > 0", "Nhánh elif d['b'] > 0 đúng sẽ thực thi trước khi chạm tới khóa thiếu 'd'"]),
    68: ("code_example", "Cách lấy số hàng, số cột của mảng 2 chiều bằng len() để duyệt và đếm các số lẻ trong ma trận là gì?", ["ROW = len(a) lấy số hàng và COL = len(a[0]) lấy số cột", "Dùng hai vòng lặp lồng nhau duyệt từng phần tử để đếm số lẻ"]),
    69: ("concept", "Khi điều kiện dừng là count <= 6 với khởi tạo bằng 0, vòng lặp chạy bao nhiêu lần và lệnh print sau vòng lặp in mấy lần?", ["Biến count tăng 1 mỗi vòng từ 0 đến 6 nên chạy đúng 7 lượt", "Câu lệnh Good bye! nằm ngoài vòng lặp nên chỉ in đúng 1 lần"]),
    70: ("debugging", "Khi đọc dãy số từ tệp text bằng .readline().split(), lỗi phổ biến nào dễ xảy ra lúc ép int nếu tệp có dòng trống hoặc Enter?", ["split() tách dòng văn bản thành mảng các chuỗi ký tự", "Ép kiểu int() từng phần tử dễ gặp lỗi khi người dùng nhấn thêm Enter trong file"]),
    71: ("concept", "Tác dụng của câu lệnh return không kèm giá trị và từ khóa pass khi khai báo thân hàm trống là gì?", ["return không giá trị lập tức kết thúc hàm và bỏ qua lệnh phía sau", "pass giúp định nghĩa hàm chưa có nội dung mà không bị lỗi cú pháp"]),
    72: ("debugging", "Khi gõ pip install wheel để chuẩn bị môi trường cài gói nhị phân, cần điều kiện gì để lệnh tải gói thành công?", ["Chạy pip install wheel từ dòng lệnh", "Yêu cầu máy có kết nối mạng ổn định để tải gói về"]),
    73: ("debugging", "Khi sử dụng thư viện nhận dạng giọng nói trong Python, tên gói lúc pip install khác gì với tên module lúc import?", ["Cài đặt qua pip install speechrecognition (viết liền) nhưng import speech_recognition (có gạch dưới)", "Dùng Recognizer và Microphone làm context manager để thu audio và gọi recognize_google"]),
    74: ("code_example", "Làm sao lấy chuỗi ngày tháng hiện tại bằng strftime và thu âm từ micro qua thư viện speech_recognition?", ["Gọi date.today().strftime('%B %d, %Y') để định dạng ngày", "Mở Microphone bằng khối with và gọi voice.listen(mic)"]),
    75: ("debugging", "Vì sao độ dài danh sách thay đổi khác nhau giữa việc append một list con bốn phần tử với phép ghép cộng hai mảng?", ["append([5,6,7,8]) chèn cả list con làm 1 phần tử nên len tăng thêm 1 (thành 5)", "Toán tử + ghép phẳng các phần tử (len=8), còn truy cập chỉ số bằng độ dài gây lỗi"]),
    76: ("debugging", "Vì sao sau khi dùng .readline().split() để đọc dãy số từ file văn bản, người dùng vẫn phải duyệt vòng lặp ép kiểu từng phần tử?", ["Kết quả từ split() mới chỉ là danh sách các chuỗi ký tự", "Cần vòng for chuyển từng chuỗi sang int và cẩn thận ký tự Enter thừa gây lỗi ép kiểu"]),
    77: ("concept", "Hai phương thức .add() và .remove() thao tác lên tập hợp set có đặc điểm gì cần lưu ý?", ["Set không đảm bảo thứ tự các phần tử sau khi biến đổi", "add() thêm phần tử mới còn remove() xóa phần tử và báo lỗi nếu không tồn tại"]),
    78: ("code_example", "Các bước khởi tạo công cụ chuyển văn bản thành giọng nói ngoại tuyến pyttsx3 để đọc lại câu phản hồi là gì?", ["Khởi tạo engine qua pyttsx3.init()", "Gọi engine.say(...) đưa văn bản vào hàng đợi rồi engine.runAndWait() để phát"]),
    79: ("concept", "Làm sao phối hợp set, dictionary, tuple và list để xử lý văn bản và lưu trữ bảng điểm lớp học?", ["Dùng set để đếm số từ phân biệt trong đoạn văn bản", "Dùng dictionary đếm tần suất ký tự và kết hợp list/tuple lưu bảng điểm"]),
    80: ("concept", "Python dùng quy tắc trình bày nào để phân biệt khối lệnh thuộc về một nhánh điều kiện?", ["Xác định thân khối lệnh bằng mức thụt đầu dòng (indentation)", "Thông thường thụt 4 khoảng trắng và là quy tắc cú pháp bắt buộc"]),
    81: ("code_example", "Cấu trúc kiểm tra điều kiện lồng nhau hoạt động thế nào khi xác thực tài khoản rồi mới kiểm tra mật khẩu?", ["Chỉ kiểm tra mật khẩu ở if bên trong khi tên đăng nhập ở if ngoài hợp lệ", "Dùng chuỗi if/elif phân tầng ngưỡng giá trị tín hiệu liên tiếp"]),
    82: ("concept", "Tại sao việc tách chương trình thành các hàm tự định nghĩa bằng từ khóa def lại quan trọng trong lập trình kỹ thuật?", ["Giúp tái sử dụng khối mã, tránh lặp lại code và dễ bảo trì mở rộng", "Dùng từ khóa def để đóng gói mô hình toán học hoặc thao tác xử lý dữ liệu"]),
    83: ("code_example", "Cách tính tích phân số bằng hàm np.trapz trên lưới điểm np.linspace và đánh giá sai số theo số điểm chia n là gì?", ["Sinh n điểm chia đều trên [0, 1] bằng np.linspace rồi tính np.trapz(y, x)", "So sánh trị tuyệt đối chênh lệch với nghiệm đúng 1/3 khi tăng n"]),
    84: ("concept", "Vì sao lập trình viên tính toán khoa học cần nắm rõ cách biểu diễn bộ nhớ và miền giá trị của kiểu dữ liệu cơ bản?", ["Ngoài logic, cần biết cách dữ liệu lưu trong bộ nhớ và phạm vi biểu diễn", "Ảnh hưởng trực tiếp tới xử lý dữ liệu lớn và bài toán khoa học"]),
    85: ("code_example", "Phương thức list.index(obj) trả về kết quả thế nào khi tìm thấy hoặc vắng mặt phần tử, còn list.reverse() hoạt động ra sao?", ["index(obj) trả về vị trí xuất hiện đầu tiên hoặc ném Exception nếu không có", "reverse() đảo thứ tự trực tiếp trên list gốc và không trả về giá trị"]),
    86: ("code_example", "Làm thế nào đóng gói các hàm tính toán cộng trừ nhân thành module riêng và gọi sử dụng ở file Python khác?", ["Lưu các hàm cong, tru, nhan vào file mymath.py", "Đặt file myexample.py cùng thư mục và dùng lệnh import mymath"]),
    87: ("code_example", "Làm sao để lớp con dog kế thừa từ lớp cha animal và ghi đè lại hành vi phương thức run()?", ["Khai báo class dog(animal) để kế thừa phương thức lớp cha", "Định nghĩa lại phương thức run(self) trong dog để ghi đè hành vi"]),
    88: ("code_example", "Thư viện nào cần cài đặt qua pip để kết nối tới cơ sở dữ liệu MySQL trong Python?", ["Python không tích hợp sẵn driver MySQL nên cần module MySQLdb", "Cài đặt thông qua lệnh pip install MySQL-python rồi import MySQLdb"]),
    89: ("concept", "Mục đích của hệ thống Redis trong ứng dụng Python và cách cài thư viện giao tiếp redis-py là gì?", ["Redis là memory cache server có hỗ trợ lưu bền vững dữ liệu (persistent)", "Cài client thông qua lệnh pip install redis để kết nối từ Python"]),
    90: ("code_example", "Trong lớp Diem biểu diễn tọa độ 2D, công thức tính khoảng cách tới gốc O và tới một điểm khác được cài đặt thế nào?", ["Hàm dat_vi_tri(self, x, y) cập nhật tọa độ self.x và self.y", "Dùng sqrt(dx*dx + dy*dy) trong khoang_cach(self, other)"]),
    91: ("code_example", "Hai hàm nào trong module json thực hiện chuyển đổi qua lại giữa chuỗi JSON và dictionary Python?", ["json.loads(jsonData) giải mã chuỗi JSON thành đối tượng Python", "json.dumps(pythonDictionary) tuần tự hóa dict ngược lại thành chuỗi JSON"]),
    92: ("code_example", "Vòng lặp huấn luyện Perceptron trong phương thức fit(self, X, y) cập nhật trọng số và dừng sớm theo điều kiện nào?", ["Khởi tạo w bằng vector 0, lặp qua từng mẫu tính update = lr * (yi - predict(xi))", "Cộng dồn cập nhật vào w, b và kiểm tra errors == 0 sau mỗi epoch"]),
    93: ("concept", "Bốn kỹ thuật phổ biến giúp hạn chế hiện tượng quá khớp (overfitting) khi huấn luyện mạng nơ-ron là gì?", ["Sử dụng điều chuẩn L2 (alpha) và Dropout tắt ngẫu nhiên nơ-ron", "Áp dụng dừng sớm (early stopping) theo validation loss và tăng cường dữ liệu"]),
    94: ("code_example", "Những thành phần sklearn nào thường ghép trong pipeline nhận dạng chữ số viết tay bằng MLPClassifier?", ["Tải dữ liệu load_digits và tách tập bằng train_test_split", "Ghép make_pipeline(StandardScaler(), ...) kết hợp GridSearchCV và classification_report"]),
    95: ("code_example", "Trong Python, cần dùng hàm và thư viện nào để lưu DataFrame ra file CSV hoặc thao tác đọc ghi file Excel?", ["Gọi df.to_csv(...) để ghi dữ liệu dạng CSV", "Cài đặt và sử dụng thư viện openpyxl để xử lý file Excel"]),
    96: ("code_example", "Câu lệnh SQLite nào dùng để bật kiểm tra khóa ngoại và truy vấn danh sách bảng trong cơ sở dữ liệu?", ["Chạy PRAGMA foreign_keys = '1' để kích hoạt ràng buộc khóa ngoại", "Truy vấn bảng hệ thống sqlite_master để xem type, name và mã SQL tạo bảng"]),
    97: ("debugging", "Khi cài các thư viện âm thanh khó build trên Windows, trình tự cài gói công cụ trung gian được khuyến nghị là gì?", ["Cài wheel bằng pip install wheel và kiểm tra chữ Successfully installed", "Tiếp tục cài pip install pipwin trước khi cài pyaudio"]),
    98: ("concept", "Làm sao khai báo một lớp Student trống chưa có thuộc tính hay phương thức mà Python không báo lỗi cú pháp?", ["Dùng từ khóa pass làm phần thân giữ chỗ bên trong class Student", "Trình thông dịch coi đó là định nghĩa lớp hợp lệ"]),
    99: ("concept", "Những quy tắc nào áp dụng cho khóa (key) và giá trị (value) khi khởi tạo một từ điển dictionary?", ["Khóa có thể là chuỗi hoặc số và phải duy nhất ở từng cấp", "Giá trị có thể là số, chuỗi, list, tuple, set hoặc dictionary lồng nhau"]),
}


def main():
    md_files = sorted(CORPUS_DIR.glob("*.md"))
    assert len(md_files) == 100
    assert len(CURATED_100) == 100

    records: List[Dict[str, Any]] = []
    for idx, md_path in enumerate(md_files):
        doc_id = md_path.stem
        raw_doc = md_path.read_text(encoding="utf-8", errors="ignore")
        cands = b.extract_verbatim_passages(raw_doc, max_candidates=25)
        if idx in OVERRIDES:
            chosen = cands[OVERRIDES[idx]]
        else:
            chosen = max(cands, key=b.score_passage)

        evidence = chosen["text"]
        assert evidence in raw_doc, f"Evidence not verbatim in {doc_id}"
        assert not b.RE_BOILERPLATE.search(evidence), f"Boilerplate leaked in {doc_id}"

        cat, query, key_facts = CURATED_100[idx]
        qw = b.tokenize_words(query)
        ew = b.tokenize_words(evidence)
        overlap = b.max_consecutive_overlap(qw, ew)
        jac = b.lexical_jaccard(qw, ew)
        assert overlap < 6, f"[{idx}] {doc_id} overlap={overlap} >= 6: {query}"
        assert jac <= 0.45, f"[{idx}] {doc_id} jaccard={jac:.3f} > 0.45: {query}"

        mod = (
            "hybrid"
            if ("```" in evidence and not evidence.strip().startswith("```"))
            else ("code" if "```" in evidence else "text")
        )

        records.append({
            "id": f"nckh_q_{idx + 1:03d}",
            "query": query,
            "language": "vi" if doc_id.startswith("VI_") else "en",
            "category": cat,
            "expected_modality": mod,
            "expected_doc_ids": [doc_id],
            "gold_section_title": chosen["heading"],
            "gold_evidence": evidence,
            "gold_key_facts": key_facts,
            "anti_leakage_stats": {
                "max_consecutive_overlap_words": overlap,
                "lexical_jaccard": round(jac, 4),
            },
        })

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")

    overlaps = [r["anti_leakage_stats"]["max_consecutive_overlap_words"] for r in records]
    jaccards = [r["anti_leakage_stats"]["lexical_jaccard"] for r in records]
    audit = {
        "total_queries": len(records),
        "vi_count": sum(1 for r in records if r["language"] == "vi"),
        "en_count": sum(1 for r in records if r["language"] == "en"),
        "modality_distribution": {m: sum(1 for r in records if r["expected_modality"] == m) for m in ["text", "code", "hybrid"]},
        "category_distribution": dict(sorted({c: sum(1 for r in records if r["category"] == c) for c in {r["category"] for r in records}}.items())),
        "exact_verbatim_span_verified": len(records),
        "boilerplate_queries": 0,
        "max_consecutive_overlap_words_max": max(overlaps),
        "max_consecutive_overlap_words_mean": round(sum(overlaps) / len(overlaps), 3),
        "lexical_jaccard_mean": round(sum(jaccards) / len(jaccards), 4),
        "lexical_jaccard_max": round(max(jaccards), 4),
    }
    AUDIT_PATH.write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print("ASSEMBLED NCKH BENCHMARK SUCCESSFULLY:")
    print(json.dumps(audit, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
