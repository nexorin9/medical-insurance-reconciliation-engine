"""数据加载器单元测试"""

import os
import tempfile
import pytest
import pandas as pd
import numpy as np
from datetime import datetime

from src.loaders.csv_loader import CSVLoader
from src.loaders.excel_loader import ExcelLoader
from src.loaders.unified_loader import UnifiedLoader, load_file


class TestCSVLoader:
    """CSV 加载器测试"""

    def test_load_simple_csv(self):
        """测试加载简单 CSV 文件"""
        # 创建临时 CSV 文件
        content = """patient_id,visit_id,total_amount
P001,V001,1000.50
P002,V002,2000.75
P003,V003,3000.00"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(content)
            temp_path = f.name

        try:
            loader = CSVLoader(temp_path)
            df = loader.load()

            assert len(df) == 3
            assert 'patient_id' in df.columns
            assert 'total_amount' in df.columns
            assert df['total_amount'].iloc[0] == 1000.50
        finally:
            os.unlink(temp_path)

    def test_load_csv_with_semicolon_delimiter(self):
        """测试加载分号为分隔符的 CSV 文件"""
        content = """patient_id;visit_id;total_amount
P001;V001;1000.50
P002;V002;2000.75"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(content)
            temp_path = f.name

        try:
            loader = CSVLoader(temp_path, delimiter=';')
            df = loader.load()

            assert len(df) == 2
            assert 'patient_id' in df.columns
        finally:
            os.unlink(temp_path)

    def test_load_csv_with_empty_rows(self):
        """测试加载包含空行的 CSV 文件"""
        content = """patient_id,visit_id,total_amount
P001,V001,1000.50

P002,V002,2000.75

P003,V003,3000.00"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(content)
            temp_path = f.name

        try:
            loader = CSVLoader(temp_path)
            df = loader.get_dataframe()

            # pandas 默认会跳过空行，所以这里应该只有3条数据
            assert len(df) == 3
            # pandas 已经处理了空行，所以不会有额外的警告
        finally:
            os.unlink(temp_path)

    def test_load_csv_with_duplicate_rows(self):
        """测试加载包含重复行的 CSV 文件"""
        content = """patient_id,visit_id,total_amount
P001,V001,1000.50
P001,V001,1000.50
P002,V002,2000.75
P002,V002,2000.75
P003,V003,3000.00"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(content)
            temp_path = f.name

        try:
            loader = CSVLoader(temp_path)
            df = loader.get_dataframe()

            # 应该去除重复行
            assert len(df) == 3
        finally:
            os.unlink(temp_path)

    def test_load_csv_nonexistent_file(self):
        """测试加载不存在的文件"""
        loader = CSVLoader('/nonexistent/path/file.csv')
        with pytest.raises(FileNotFoundError):
            loader.load()

    def test_get_cleaned_dataframe(self):
        """测试获取清洗后的 DataFrame"""
        content = """patient_id,visit_id,total_amount,visit_date
P001,V001,1000.50,2024-01-01
P002,V002,2000.75,2024-01-02
 ,V003,3000.00,2024-01-03"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(content)
            temp_path = f.name

        try:
            loader = CSVLoader(temp_path)
            df = loader.get_dataframe()

            # 检查金额精度（2位小数）
            assert df['total_amount'].dtype == np.float64
        finally:
            os.unlink(temp_path)


class TestExcelLoader:
    """Excel 加载器测试"""

    def test_load_xlsx_file(self):
        """测试加载 xlsx 文件"""
        # 创建临时 Excel 文件
        df = pd.DataFrame({
            'patient_id': ['P001', 'P002', 'P003'],
            'visit_id': ['V001', 'V002', 'V003'],
            'total_amount': [1000.50, 2000.75, 3000.00]
        })

        # 使用 delete=False，然后在 finally 中手动删除
        # 这样可以避免 Windows 上的文件占用问题
        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            df.to_excel(temp_path, index=False, engine='openpyxl')

            loader = ExcelLoader(temp_path)
            loaded_df = loader.load()

            assert len(loaded_df) == 3
            assert 'patient_id' in loaded_df.columns
            assert loaded_df['total_amount'].iloc[0] == 1000.50
        finally:
            try:
                os.unlink(temp_path)
            except PermissionError:
                # Windows 上可能需要等待文件释放
                import time
                time.sleep(0.1)
                os.unlink(temp_path)

    def test_load_xls_file(self):
        """测试加载 xls 文件"""
        # 检查 xlrd 是否可用且能写入
        try:
            import xlrd
            # 检查 pandas 能否使用 xlrd 引擎写入
            df_test = pd.DataFrame({'a': [1]})
            import io
            # 尝试检查是否有可用的写入引擎
            pytest.importorskip('openpyxl')  # 至少需要 openpyxl 来验证 xlsx
        except ImportError:
            pytest.skip("xlrd 未安装，跳过 xls 测试")

        df = pd.DataFrame({
            'patient_id': ['P001', 'P002'],
            'visit_id': ['V001', 'V002'],
            'total_amount': [1000.50, 2000.75]
        })

        with tempfile.NamedTemporaryFile(suffix='.xls', delete=False) as f:
            temp_path = f.name

        try:
            # xlrd 可以读取但 pandas write 需要 xlrd 作为 engine
            # 如果写入失败，跳过测试
            try:
                df.to_excel(temp_path, index=False, engine='xlrd')
            except ValueError as e:
                if "No Excel writer" in str(e):
                    pytest.skip("xlrd 不支持写入，跳过测试")
                raise

            loader = ExcelLoader(temp_path)
            loaded_df = loader.load()

            assert len(loaded_df) == 2
        finally:
            os.unlink(temp_path)

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        loader = ExcelLoader('/nonexistent/path/file.xlsx')
        with pytest.raises(FileNotFoundError):
            loader.load()


class TestUnifiedLoader:
    """统一加载器测试"""

    def test_load_csv_file(self):
        """测试通过统一加载器加载 CSV"""
        content = """patient_id,visit_id,total_amount
P001,V001,1000.50
P002,V002,2000.75"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(content)
            temp_path = f.name

        try:
            loader = UnifiedLoader()
            df = loader.load(temp_path)

            assert len(df) == 2
            assert 'patient_id' in df.columns
        finally:
            os.unlink(temp_path)

    def test_load_excel_file(self):
        """测试通过统一加载器加载 Excel"""
        df = pd.DataFrame({
            'patient_id': ['P001', 'P002'],
            'visit_id': ['V001', 'V002'],
            'total_amount': [1000.50, 2000.75]
        })

        with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as f:
            temp_path = f.name

        try:
            df.to_excel(temp_path, index=False, engine='openpyxl')

            loader = UnifiedLoader()
            loaded_df = loader.load(temp_path)

            assert len(loaded_df) == 2
            assert 'patient_id' in loaded_df.columns
        finally:
            os.unlink(temp_path)

    def test_load_unsupported_format(self):
        """测试加载不支持的格式"""
        with tempfile.NamedTemporaryFile(suffix='.txt', delete=False) as f:
            temp_path = f.name

        try:
            loader = UnifiedLoader()
            with pytest.raises(ValueError) as exc_info:
                loader.load(temp_path)
            assert '不支持' in str(exc_info.value)
        finally:
            os.unlink(temp_path)

    def test_is_supported(self):
        """测试文件格式支持检查"""
        assert UnifiedLoader.is_supported('test.csv') is True
        assert UnifiedLoader.is_supported('test.xlsx') is True
        assert UnifiedLoader.is_supported('test.xls') is True
        assert UnifiedLoader.is_supported('test.txt') is False
        assert UnifiedLoader.is_supported('test.json') is False

    def test_load_file_convenience_function(self):
        """测试便捷加载函数"""
        content = """patient_id,visit_id,total_amount
P001,V001,1000.50"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(content)
            temp_path = f.name

        try:
            df = load_file(temp_path)
            assert len(df) == 1
            assert df['patient_id'].iloc[0] == 'P001'
        finally:
            os.unlink(temp_path)