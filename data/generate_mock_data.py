"""
生成模拟医保三账数据
生成 his_settlement.csv、insurance_return.csv、department_self_pay.csv
注入三类差异：接口翻译错误、平台计算差异、录入失误
"""
import csv
import random
from datetime import datetime, timedelta
from faker import Faker

fake = Faker('zh_CN')
random.seed(42)

# 基础数据池
DEPARTMENTS = ['呼吸内科', '心内科', '消化内科', '神经内科', '内分泌科', '肾内科', '血液科', '风湿免疫科']
DIAGNOSES = [
    '急性支气管炎', '社区获得性肺炎', '慢性阻塞性肺疾病', '急性心肌梗死',
    '心绞痛', '心力衰竭', '胃炎', '消化性溃疡', '脑梗死', 'TIA',
    '糖尿病', '甲状腺功能亢进', '急性肾小球肾炎', '缺铁性贫血', '类风湿性关节炎'
]
DRG_CODES = ['AB19', 'AB29', 'AB39', 'BB19', 'BB29', 'CB19', 'CB29', 'DB19', 'DB29', 'EB19']
DRG_NAMES = {
    'AB19': '呼吸系统感染/炎症', 'AB29': '呼吸系统肿瘤', 'AB39': '胸腔积液',
    'BB19': '循环系统感染', 'BB29': '心力衰竭', 'CB19': '消化系统感染',
    'CB29': '消化系统肿瘤', 'DB19': '神经系统感染', 'DB29': '脑梗死', 'EB19': '糖尿病'
}
# HIS项目编码 -> (项目名, 单价范围)
HIS_ITEMS = [
    ('HIS001', '血清淀粉酶测定', (20, 50)),
    ('HIS002', '肝功能全套', (80, 150)),
    ('HIS003', '血常规', (15, 30)),
    ('HIS004', '尿常规', (10, 25)),
    ('HIS005', '凝血功能', (60, 120)),
    ('HIS006', '肾功能', (40, 80)),
    ('HIS007', '血脂分析', (50, 100)),
    ('HIS008', '血糖测定', (8, 20)),
    ('HIS009', '电解质', (30, 60)),
    ('HIS010', '心肌标志物', (100, 200)),
    ('HIS011', '腹部B超', (80, 150)),
    ('HIS012', '胸部X片', (50, 100)),
    ('HIS013', '心电图', (30, 60)),
    ('HIS014', '肺功能', (60, 120)),
    ('HIS015', '血气分析', (50, 100)),
]
# HIS编码 -> 医保国标编码映射
HIS_TO_NATIONAL = {
    'HIS001': 'YBJH001', 'HIS002': 'YBJH002', 'HIS003': 'YBJH003',
    'HIS004': 'YBJH004', 'HIS005': 'YBJH005', 'HIS006': 'YBJH006',
    'HIS007': 'YBJH007', 'HIS008': 'YBJH008', 'HIS009': 'YBJH009',
    'HIS010': 'YBJH010', 'HIS011': 'YBJH011', 'HIS012': 'YBJH012',
    'HIS013': 'YBJH013', 'HIS014': 'YBJH014', 'HIS015': 'YBJH015',
}
# 医保项目名称（略有不同）
NATIONAL_ITEM_NAMES = {
    'YBJH001': '淀粉酶测定', 'YBJH002': '肝功系列', 'YBJH003': '血细胞分析',
    'YBJH004': '尿细胞分析', 'YBJH005': '凝血六项', 'YBJH006': '肾功系列',
    'YBJH007': '血脂系列', 'YBJH008': '血糖检测', 'YBJH009': '电解质检测',
    'YBJH010': '心梗三项', 'YBJH011': '腹部彩超', 'YBJH012': '胸片',
    'YBJH013': '常规心电图', 'YBJH014': '肺通气功能', 'YBJH015': '血气分析',
}


def generate_base_records(n=50):
    """生成基础记录"""
    records = []
    base_date = datetime(2024, 1, 1)
    for i in range(n):
        patient_id = f'P{str(i+1).zfill(3)}'
        visit_id = f'V{(base_date + timedelta(days=i//5)).strftime("%Y%m%d")}{str(i+1).zfill(3)}'
        diagnosis = random.choice(DIAGNOSES)
        drg_code = random.choice(DRG_CODES)
        department = random.choice(DEPARTMENTS)

        # 随机选择1-5个项目
        n_items = random.randint(1, 5)
        item_codes = random.sample([item[0] for item in HIS_ITEMS], min(n_items, len(HIS_ITEMS)))

        for j, item_code in enumerate(item_codes):
            entry = next(x for x in HIS_ITEMS if x[0] == item_code)
            item_name, (price_min, price_max) = entry[1], entry[2]
            quantity = random.randint(1, 5)
            unit_price = round(random.uniform(price_min, price_max), 2)
            total_amount = round(unit_price * quantity, 2)

            records.append({
                'patient_id': patient_id,
                'visit_id': visit_id,
                'diagnosis': diagnosis,
                'drg_code': drg_code,
                'department': department,
                'item_code': item_code,
                'item_name': item_name,
                'quantity': quantity,
                'unit_price': unit_price,
                'total_amount': total_amount,
                'record_idx': f'{i}-{j}',  # 用于追踪同一次就诊的多个项目
            })
    return records


def inject_differences(his_records):
    """注入三类差异，返回修改后的记录"""
    his_records = [r.copy() for r in his_records]

    # 分类注入差异
    interface_error_indices = set()
    platform_diff_indices = set()
    entry_error_indices = set()

    # 选择注入差异的记录（约30%的记录有差异）
    n_anomaly = int(len(his_records) * 0.3)
    anomaly_indices = random.sample(range(len(his_records)), min(n_anomaly, len(his_records)))

    # 分配差异类型
    for idx in anomaly_indices:
        if len(interface_error_indices) < n_anomaly * 0.4:
            interface_error_indices.add(idx)
        elif len(platform_diff_indices) < n_anomaly * 0.4:
            platform_diff_indices.add(idx)
        elif len(entry_error_indices) < n_anomaly * 0.2:
            entry_error_indices.add(idx)

    for idx in interface_error_indices:
        # 接口翻译错误：HIS用院内码，医保用国标码
        # 只修改HIS的item_code，国标码在insurance中体现
        his_records[idx]['item_code'] = HIS_TO_NATIONAL.get(his_records[idx]['item_code'], his_records[idx]['item_code'])

    for idx in platform_diff_indices:
        # 平台计算差异：金额有小幅差异（DRG费率变化或四舍五入）
        original = his_records[idx]['total_amount']
        diff_rate = random.uniform(0.01, 0.05)  # 1%-5%差异
        if random.random() > 0.5:
            his_records[idx]['unit_price'] = round(his_records[idx]['unit_price'] * (1 + diff_rate), 2)
        else:
            his_records[idx]['unit_price'] = round(his_records[idx]['unit_price'] * (1 - diff_rate), 2)
        his_records[idx]['total_amount'] = round(his_records[idx]['unit_price'] * his_records[idx]['quantity'], 2)

    for idx in entry_error_indices:
        # 录入失误：金额错误（放大或缩小10倍，或小数点错位）
        original = his_records[idx]['total_amount']
        error_type = random.choice(['multiply_10', 'divide_10', 'decimal_shift'])
        if error_type == 'multiply_10':
            his_records[idx]['total_amount'] = round(original * 10, 2)
        elif error_type == 'divide_10':
            his_records[idx]['total_amount'] = round(original / 10, 2)
        else:  # decimal_shift
            digits = str(original).replace('.', '')
            if len(digits) >= 2:
                # 把最后两位换位
                new_digits = digits[:-2] + digits[-1] + digits[-2]
                his_records[idx]['total_amount'] = round(float(new_digits) / (100 if '.' in str(original) else 1), 2)

    return his_records, interface_error_indices, platform_diff_indices, entry_error_indices


def write_his_settlement(records, filename):
    """写入HIS结算数据"""
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'patient_id', 'visit_id', 'diagnosis', 'drg_code',
            'item_code', 'item_name', 'quantity', 'unit_price', 'total_amount'
        ])
        writer.writeheader()
        for r in records:
            writer.writerow({
                'patient_id': r['patient_id'],
                'visit_id': r['visit_id'],
                'diagnosis': r['diagnosis'],
                'drg_code': r['drg_code'],
                'item_code': r['item_code'],
                'item_name': r['item_name'],
                'quantity': r['quantity'],
                'unit_price': r['unit_price'],
                'total_amount': r['total_amount'],
            })
    print(f"生成 {filename}")


def write_insurance_return(his_records, interface_error_indices, platform_diff_indices, entry_error_indices, filename):
    """写入医保平台回传数据"""
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'patient_id', 'visit_id', 'diagnosis', 'drg_code',
            'item_code', 'item_name', 'quantity', 'unit_price', 'total_amount'
        ])
        writer.writeheader()
        for idx, r in enumerate(his_records):
            # 医保平台用国标编码
            # 先找到原始HIS编码
            original_item_code = r['item_code']
            # 尝试反向映射（如果当前是国标码，说明是接口翻译错误，医保平台应该用相同码）
            # 如果当前还是院内码，则需要转换成国标码
            national_code = HIS_TO_NATIONAL.get(original_item_code, original_item_code)
            national_name = NATIONAL_ITEM_NAMES.get(national_code, r['item_name'])

            total = r['total_amount']
            # 平台计算差异：在HIS金额基础上再调整（因为是平台计算的，和HIS不同）
            if idx in platform_diff_indices:
                # 进一步增加平台计算差异
                total = round(total * random.uniform(0.98, 1.02), 2)

            writer.writerow({
                'patient_id': r['patient_id'],
                'visit_id': r['visit_id'],
                'diagnosis': r['diagnosis'],
                'drg_code': r['drg_code'],  # DRG编码也可能不同，但这里简化处理
                'item_code': national_code,
                'item_name': national_name,
                'quantity': r['quantity'],
                'unit_price': round(total / r['quantity'], 2) if r['quantity'] > 0 else 0,
                'total_amount': total,
            })
    print(f"生成 {filename}")


def write_department_self_pay(his_records, interface_error_indices, platform_diff_indices, entry_error_indices, filename):
    """写入科室自付记录"""
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'patient_id', 'visit_id', 'department',
            'item_code', 'item_name', 'quantity', 'self_pay_amount'
        ])
        writer.writeheader()
        for idx, r in enumerate(his_records):
            amount = r['total_amount']
            # 科室自付记录的部分差异：部分记录与HIS不一致
            if idx in entry_error_indices:
                # 录入失误在科室自付中体现（金额错误）
                pass  # already wrong in his_records
            elif idx in interface_error_indices:
                # 接口翻译错误可能导致金额小偏差
                amount = round(amount * random.uniform(0.99, 1.01), 2)

            writer.writerow({
                'patient_id': r['patient_id'],
                'visit_id': r['visit_id'],
                'department': r['department'],
                'item_code': r['item_code'],
                'item_name': r['item_name'],
                'quantity': r['quantity'],
                'self_pay_amount': amount,
            })
    print(f"生成 {filename}")


def main():
    import os
    output_dir = os.path.dirname(os.path.abspath(__file__))

    print("生成模拟医保三账数据...")
    print("=" * 50)

    # 生成基础数据
    base_records = generate_base_records(50)
    print(f"生成基础记录: {len(base_records)} 条")

    # 注入差异
    modified_records, ie, pd, ee = inject_differences(base_records)
    print(f"注入差异:")
    print(f"  - 接口翻译错误: {len(ie)} 条")
    print(f"  - 平台计算差异: {len(pd)} 条")
    print(f"  - 录入失误: {len(ee)} 条")

    # 写入三账数据
    write_his_settlement(modified_records, os.path.join(output_dir, 'his_settlement.csv'))
    write_insurance_return(modified_records, ie, pd, ee, os.path.join(output_dir, 'insurance_return.csv'))
    write_department_self_pay(modified_records, ie, pd, ee, os.path.join(output_dir, 'department_self_pay.csv'))

    print("=" * 50)
    print("生成完成!")


if __name__ == '__main__':
    main()