"""生成固定内容、以当天为上架日期的离线验收样本。"""
import csv
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook
from PIL import Image, ImageDraw


def main():
    root = Path(__file__).resolve().parents[1]
    folder = root / "tests/fixtures"
    folder.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    rows = [
        ["A001", "亚克力展示盒", "家居", "¥25.80-39.00元", "约320克", "25*18*12cm", today, ""],
        ["A002", "成人收藏拼装积木 不含胶水", "积木", "¥40-65", "0.45kg", "25x20x15cm", today, ""],
        ["A003", "桌面树脂摆件", "树脂品", 49, "0.4kg", "20x15x10cm", today, ""],
        ["A004", "园艺铁艺花架", "户外", 88, "3.5kg", "60*30*20cm", today, ""],
        ["A005", "金属桌面装饰品", "装饰品", 59, "0.3kg", "20x15x10cm", today, ""],
        ["A006", "木质收藏模型 不含胶水", "模型", 69, "0.4kg", "25x20x15cm", today, ""],
        ["A007", "手工编织工艺品", "工艺品", 39, "0.3kg", "20x15x10cm", today, ""],
        ["A008", "剃须刀置物架（不含刀）", "家居", 29, "0.25kg", "20x15x10cm", today, ""],
        ["A009", "亚克力收纳盒（无重量）", "家居", 38, "", "25x18x12cm", today, ""],
        ["R001", "园艺花卉种子", "户外", 35, "0.2kg", "20x15x10cm", today, ""],
        ["R002", "花盆配套化肥", "户外", 39, "0.4kg", "20x15x10cm", today, ""],
        ["R003", "拼装模型胶水套装", "模型", 45, "0.4kg", "25x18x12cm", today, ""],
        ["R004", "带灯发光积木 内置电池", "积木", 69, "0.4kg", "25x18x12cm", today, ""],
        ["R005", "0-3岁早教大颗粒积木", "积木", 35, "0.4kg", "25x18x12cm", today, ""],
        ["R006", "超重木质展示架", "家居", 88, "10.1kg", "60x30x20cm", today, ""],
        ["R007", "超长户外支架", "户外", 88, "3.5kg", "201x20x10cm", today, ""],
        ["R008", "乐高 LEGO 亚克力展示盒", "家居", 45, "0.4kg", "25x18x12cm", today, ""],
        ["R009", "树脂流沙水晶球", "树脂品", 49, "0.4kg", "20x15x10cm", today, ""],
        ["R010", "户外攀岩安全绳", "户外", 88, "0.4kg", "25x18x12cm", today, ""],
        ["R011", "桌面收纳盒", "家居", 19, "0.4kg", "25x18x12cm", today, ""],
        ["R012", "旧款收纳盒", "家居", 39, "0.4kg", "25x18x12cm", (date.today()-timedelta(days=61)).isoformat(), ""],
        ["P001", "超体积桌面展示架", "家居", 88, "3.5kg", "120x40x30cm", today, ""],
    ]
    with (folder / "dirty_1688_sample.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["货号", "商品标题", "类目", "拿货价", "包装重量", "包装尺寸", "上架日期", "图片链接"])
        writer.writerows(rows)
    book = Workbook(); book.active.title = "使用说明"; book.active.append(["仅供软件测试，正式上架请使用卖家后台下载的类目模板"])
    sheet = book.create_sheet("Товары")
    sheet.append(["Ozon 模拟模板"]); sheet.append([])
    sheet.append(["Артикул продавца", "Название товара", "Цена, руб.", "Ссылка на главное фото", "Ссылки на дополнительные фото"])
    book.save(folder / "mock_ozon_template.xlsx"); book.close()
    image = Image.new("RGBA", (256, 256), "#173d52")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((35, 45, 220, 220), 28, fill="#e3f0ff")
    draw.rectangle((62, 25, 195, 75), fill="#5f8af4")
    draw.line((80, 142, 112, 177, 181, 105), fill="#2155d9", width=18)
    image.save(root / "assets/app_icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (128, 128), (256, 256)])
    print(f"已生成 {len(rows)} 个商品样本、模拟模板和应用图标")


if __name__ == "__main__": main()
