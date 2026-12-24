"""FHSC financial-statement fields mapped to SSI's canonical line codes.

FHSC's direct statement endpoint returns one wide record per period with
Vietnamese keys written without accents (``tongcongtaisan`` = "tổng cộng tài
sản"). This module names each line with a canonical code (``BS_TOTAL_ASSETS``)
so the ratio definitions in ``foundation/quant/spec/fa.md`` can be evaluated.

The map was written by SSI from the meaning of each FHSC key and checked on
the provider rows of the four statement templates (DN = companies, TCTD =
banks, CTCK = brokers, DNPNT = insurers); it was not copied from any vendor
package. Keys are tried in order and the first finite value wins. Provider
signs are kept as sent (FHSC reports most expense lines of banks, brokers and
insurers as negative numbers); the ratio definitions apply magnitudes where
the sign is not meaningful.
"""
from __future__ import annotations

import re

import math
import unicodedata
from typing import Any, Iterable

STATEMENTS = ("balance", "income", "cash")

# code: (statement, FHSC keys in priority order, meaning in Vietnamese)
FIELDS: dict[str, tuple[str, tuple[str, ...], str]] = {
    # Balance sheet: totals
    "BS_TOTAL_ASSETS": ("balance", ("tongcongtaisan", "tongtaisan"), "Tổng tài sản"),
    "BS_TOTAL_LIABILITIES": ("balance", ("nophaitra", "tongnophaitra"), "Nợ phải trả"),
    "BS_EQUITY": ("balance", ("vonchusohuu", "vonchusohuu_tong"), "Vốn chủ sở hữu (gồm cổ đông không kiểm soát)"),
    "BS_MINORITY_INTEREST": ("balance", ("loiichcodongkhongkiemsoat", "loiichcuacodongthieuso_bs"), "Lợi ích cổ đông không kiểm soát"),
    "BS_SHORT_TERM_ASSETS": ("balance", ("taisannganhan",), "Tài sản ngắn hạn"),
    "BS_LONG_TERM_ASSETS": ("balance", ("taisandaihan",), "Tài sản dài hạn"),
    "BS_SHORT_TERM_LIABILITIES": ("balance", ("nonganhan",), "Nợ ngắn hạn"),
    "BS_LONG_TERM_LIABILITIES": ("balance", ("nodaihan",), "Nợ dài hạn"),
    # Balance sheet: cash and investments
    "BS_CASH_AND_CASH_EQUIVALENTS": ("balance", ("tienvacackhoantuongduongtien",), "Tiền và tương đương tiền"),
    "BS_CASH": ("balance", ("tien", "tienmatvangbacdaquy"), "Tiền (ngân hàng: tiền mặt, vàng bạc, đá quý)"),
    "BS_CASH_EQUIVALENTS": ("balance", ("cackhoantuongduongtien",), "Các khoản tương đương tiền"),
    "BS_SHORT_TERM_INVESTMENTS": ("balance", ("cackhoandaututaichinhnganhan",), "Đầu tư tài chính ngắn hạn"),
    "BS_HELD_TO_MATURITY_SHORT_TERM": ("balance", ("dautunamgiudenngaydaohan_dttcnh", "dautugiudenngaydaohan"), "Đầu tư nắm giữ đến ngày đáo hạn ngắn hạn"),
    "BS_TRADING_SECURITIES": ("balance", ("chungkhoankinhdoanh", "chungkhoankd"), "Chứng khoán kinh doanh"),
    "BS_LONG_TERM_INVESTMENTS": ("balance", ("daututaichinhdaihan", "cackhoandaututaichinhdaihan", "taisantcdaihan"), "Đầu tư tài chính dài hạn"),
    "BS_INVESTMENTS_IN_ASSOCIATES": ("balance", ("dautuvaocongtylienketliendoanh", "gopvonliendoanh"), "Đầu tư vào công ty liên kết, liên doanh"),
    "BS_FVTPL_FINANCIAL_ASSETS": ("balance", ("taisantcfvtpl",), "Tài sản tài chính FVTPL (công ty chứng khoán)"),
    "BS_AFS_FINANCIAL_ASSETS": ("balance", ("cackhoantcsansangdebanafs",), "Tài sản tài chính sẵn sàng để bán AFS"),
    # Balance sheet: receivables, inventories, payables
    "BS_SHORT_TERM_RECEIVABLES": ("balance", ("cackhoanphaithunganhan", "tongcackhoanphaithunganhan"), "Phải thu ngắn hạn"),
    "BS_SHORT_TERM_TRADE_RECEIVABLES": ("balance", ("phaithukhachhang",), "Phải thu khách hàng ngắn hạn"),
    "BS_LONG_TERM_RECEIVABLES": ("balance", ("cackhoanphaithudaihan",), "Phải thu dài hạn"),
    "BS_PREPAYMENTS_TO_SUPPLIERS": ("balance", ("tratruocchonguoiban",), "Trả trước cho người bán"),
    "BS_INVENTORIES": ("balance", ("hangtonkho_tong", "hangtonkhorong"), "Hàng tồn kho, thuần (sau dự phòng)"),
    "BS_INVENTORIES_GROSS": ("balance", ("hangtonkho",), "Hàng tồn kho, giá gốc"),
    "BS_INVENTORY_PROVISION": ("balance", ("duphonggiamgiahangtonkho",), "Dự phòng giảm giá hàng tồn kho"),
    "BS_SHORT_TERM_TRADE_PAYABLES": ("balance", ("phaitranguoibannganhan", "phaitranhacungcapnganhan", "phaitranguoiban"), "Phải trả người bán ngắn hạn"),
    "BS_ADVANCES_FROM_CUSTOMERS": ("balance", ("nguoimuatratientruocnganhan", "nguoimuatratientruoc"), "Người mua trả tiền trước"),
    # Balance sheet: fixed assets
    "BS_FIXED_ASSETS": ("balance", ("taisancodinh",), "Tài sản cố định"),
    "BS_TANGIBLE_FIXED_ASSETS": ("balance", ("taisancodinhhuuhinh",), "Tài sản cố định hữu hình"),
    "BS_INTANGIBLE_FIXED_ASSETS": ("balance", ("taisancodinhvohinh",), "Tài sản cố định vô hình"),
    "BS_CAPITAL_CONSTRUCTION_IN_PROGRESS": ("balance", ("chiphixaydungcobandodang", "cpxaydungcobandodang"), "Xây dựng cơ bản dở dang"),
    "BS_INVESTMENT_PROPERTIES": ("balance", ("batdongsandautu",), "Bất động sản đầu tư"),
    "BS_GOODWILL": ("balance", ("loithethuongmai",), "Lợi thế thương mại"),
    # Balance sheet: borrowings and equity
    "BS_SHORT_TERM_BORROWINGS": ("balance", ("vayvanothuetaichinhnganhan", "vayvanothuetcnganhan", "vaynganhan"), "Vay và nợ thuê tài chính ngắn hạn"),
    "BS_LONG_TERM_BORROWINGS": ("balance", ("vayvanothuetaichinhdaihan", "vayvanothuetcdaihan", "vaydaihan"), "Vay và nợ thuê tài chính dài hạn"),
    "BS_OWNERS_CAPITAL": ("balance", ("vongopcuachusohuu", "vondieule", "vongop"), "Vốn góp của chủ sở hữu (vốn điều lệ)"),
    "BS_SHARE_PREMIUM": ("balance", ("thangduvoncophan",), "Thặng dư vốn cổ phần"),
    "BS_TREASURY_SHARES": ("balance", ("cophieuquy",), "Cổ phiếu quỹ"),
    "BS_RETAINED_EARNINGS": ("balance", ("loinhuansauthuechuaphanphoi", "lnsauthuechuaphanphoi", "lnstchuaphanphoi", "loinhuanchuaphanphoi"), "Lợi nhuận sau thuế chưa phân phối"),
    # Balance sheet: banks (TCTD)
    "BS_LOANS": ("balance", ("chovaykhachhang", "cackhoanchovay"), "Cho vay khách hàng (ngân hàng); cho vay ký quỹ (công ty chứng khoán)"),
    "BS_LOANS_NET": ("balance", ("chovaykhachhangrong",), "Cho vay khách hàng, thuần"),
    "BS_PROVISION_LOANS_TO_CUSTOMERS": ("balance", ("duphongruirochovaykhachhang",), "Dự phòng rủi ro cho vay khách hàng"),
    "BS_CUSTOMER_DEPOSITS": ("balance", ("tienguicuakhachhang",), "Tiền gửi của khách hàng"),
    "BS_INTEREST_AND_FEE_RECEIVABLES": ("balance", ("cackhoanlaiphiphaithu",), "Các khoản lãi, phí phải thu"),
    "BS_DEPOSITS_AT_STATE_BANK": ("balance", ("tienguitainganhangnhanuoc",), "Tiền gửi tại Ngân hàng Nhà nước"),
    "BS_DEPOSITS_AND_LOANS_TO_OTHER_CREDIT_INSTITUTIONS": ("balance", ("tienguivachovaycactctdkhac",), "Tiền gửi và cho vay các TCTD khác"),
    "BS_INVESTMENT_SECURITIES": ("balance", ("chungkhoandautu",), "Chứng khoán đầu tư"),
    "BS_DEPOSITS_AND_BORROWINGS_FROM_OTHER_CREDIT_INSTITUTIONS": ("balance", ("tienguivavaycactochuctindungkhac",), "Tiền gửi và vay các TCTD khác"),
    "BS_VALUABLE_PAPERS_ISSUED": ("balance", ("phathanhgiaytocogia",), "Phát hành giấy tờ có giá"),
    "BS_GOVERNMENT_AND_STATE_BANK_DEBTS": ("balance", ("cackhoannochinhphuvanhnn",), "Các khoản nợ Chính phủ và NHNN"),
    # Balance sheet: other lines
    "BS_TOTAL_RESOURCES": ("balance", ("tongcongnguonvon", "tongnguonvon", "nophaitravavonchusohuu"), "Tổng nguồn vốn (= tổng tài sản)"),
    "BS_OTHER_SHORT_TERM_RECEIVABLES": ("balance", ("cackhoanphaithukhac",), "Phải thu ngắn hạn khác"),
    "BS_SHORT_TERM_PREPAYMENTS": ("balance", ("chiphitratruocnganhan", "cptratruocnganhan"), "Chi phí trả trước ngắn hạn"),
    "BS_LONG_TERM_PREPAYMENTS": ("balance", ("chiphitratruocdaihan", "cptratruocdaihan"), "Chi phí trả trước dài hạn"),
    "BS_LONG_TERM_ASSETS_IN_PROGRESS": ("balance", ("taisandodangdaihan",), "Tài sản dở dang dài hạn"),
    "BS_HELD_TO_MATURITY_LONG_TERM": ("balance", ("dautunamgiudenngaydaohan_dttcdh", "dautudaihangiudenngaydaohan"), "Đầu tư nắm giữ đến ngày đáo hạn dài hạn"),
    "BS_DEFERRED_TAX_ASSETS": ("balance", ("taisanthuethunhaphoanlai", "taisanthuetndnhoanlai"), "Tài sản thuế thu nhập hoãn lại"),
    "BS_DEFERRED_TAX_LIABILITIES": ("balance", ("thuethunhaphoanlaiphaitra",), "Thuế thu nhập hoãn lại phải trả"),
    "BS_TAXES_PAYABLE": ("balance", ("thuevacackhoanphainopnhanuoc",), "Thuế và các khoản phải nộp Nhà nước"),
    "BS_PAYABLES_TO_EMPLOYEES": ("balance", ("phaitranguoilaodong",), "Phải trả người lao động"),
    "BS_SHORT_TERM_ACCRUED_EXPENSES": ("balance", ("chiphiphaitranganhan", "cpphaitranganhan", "chiphiphaitra"), "Chi phí phải trả ngắn hạn"),
    "BS_SHORT_TERM_UNEARNED_REVENUE": ("balance", ("doanhthuchuathuchiennganhan",), "Doanh thu chưa thực hiện ngắn hạn"),
    "BS_BONUS_AND_WELFARE_FUND": ("balance", ("quykhenthuongphucloi",), "Quỹ khen thưởng, phúc lợi"),
    "BS_INVESTMENT_AND_DEVELOPMENT_FUND": ("balance", ("quydautuphattrien",), "Quỹ đầu tư phát triển"),
    # Balance sheet: banks, more lines
    "BS_LOANS_TO_OTHER_CREDIT_INSTITUTIONS": ("balance", ("chovaycactctdkhac",), "Cho vay các TCTD khác"),
    "BS_DEPOSITS_AT_OTHER_CREDIT_INSTITUTIONS": ("balance", ("tienvangguitaitctdkhac",), "Tiền, vàng gửi tại các TCTD khác"),
    "BS_DEPOSITS_FROM_OTHER_CREDIT_INSTITUTIONS": ("balance", ("tienguicuacactctdkhac",), "Tiền gửi của các TCTD khác"),
    "BS_BORROWINGS_FROM_OTHER_CREDIT_INSTITUTIONS": ("balance", ("vaycactctdkhac",), "Vay các TCTD khác"),
    "BS_AVAILABLE_FOR_SALE_SECURITIES": ("balance", ("chungkhoandautusansangdeban",), "Chứng khoán đầu tư sẵn sàng để bán"),
    "BS_HELD_TO_MATURITY_SECURITIES": ("balance", ("chungkhoandautugiudenngaydaohan",), "Chứng khoán đầu tư giữ đến ngày đáo hạn"),
    "BS_INTEREST_AND_FEE_PAYABLES": ("balance", ("cackhoanlaiphiphaitra",), "Các khoản lãi, phí phải trả"),
    "BS_CREDIT_INSTITUTION_CAPITAL": ("balance", ("voncuatochuctindung",), "Vốn của tổ chức tín dụng"),
    "BS_CREDIT_INSTITUTION_FUNDS": ("balance", ("quycuatochuctindung",), "Quỹ của tổ chức tín dụng"),
    # Balance sheet: insurers
    "BS_INSURANCE_TECHNICAL_RESERVES": ("balance", ("duphongnghiepvubaohiem",), "Dự phòng nghiệp vụ bảo hiểm"),
    "BS_REINSURANCE_ASSETS": ("balance", ("taisantaibaohiem",), "Tài sản tái bảo hiểm"),
    # Income statement
    "IS_NET_REVENUE": ("income", ("doanhthuthuanvebanhangvacungcapdichvu", "doanhthuhoatdong", "doanhthuthuan"), "Doanh thu thuần"),
    "IS_GROSS_REVENUE": ("income", ("doanhthubanhangvacungcapdichvu", "doanhthuphibaohiem"), "Doanh thu gộp"),
    "IS_COST_OF_GOODS_SOLD": ("income", ("giavonhangban",), "Giá vốn hàng bán"),
    "IS_GROSS_PROFIT": ("income", ("loinhuangopvebanhangvacungcapdichvu", "lngop"), "Lợi nhuận gộp"),
    "IS_FINANCIAL_INCOME": ("income", ("doanhthuhoatdongtaichinh", "doanhthuhdtaichinh", "doanhthuhoatdongtc"), "Doanh thu hoạt động tài chính"),
    "IS_FINANCIAL_EXPENSES": ("income", ("chiphitaichinh", "cptc"), "Chi phí tài chính"),
    "IS_INTEREST_EXPENSES": ("income", ("trongdochiphilaivay", "cplaivay_pl"), "Chi phí lãi vay"),
    "IS_SELLING_EXPENSES": ("income", ("chiphibanhang",), "Chi phí bán hàng"),
    "IS_GENERAL_AND_ADMINISTRATIVE_EXPENSES": ("income", ("chiphiquanlydoanhnghiep", "chiphiquanlydn", "cpql"), "Chi phí quản lý doanh nghiệp"),
    "IS_OPERATING_PROFIT": ("income", ("loinhuanthuantuhoatdongkinhdoanh", "lnthuantuhdkd", "ketquahoatdongkd"), "Lợi nhuận thuần từ hoạt động kinh doanh"),
    "IS_OTHER_INCOME": ("income", ("thunhapkhac", "thunhaptuhoatdongkhac"), "Thu nhập khác"),
    "IS_OTHER_PROFIT": ("income", ("loinhuankhac", "lnkhac", "lailothuantuhoatdongkhac"), "Lợi nhuận khác"),
    "IS_SHARE_OF_ASSOCIATES_AND_JOINT_VENTURES_RESULT": ("income", ("phanlailohoaclotrongcongtyliendoanhlienket", "lailotucongtyliendoanhlienket"), "Lãi/lỗ công ty liên doanh, liên kết"),
    "IS_PROFIT_BEFORE_TAX": ("income", ("tongloinhuanketoantruocthue", "tonglnketoantruocthue", "tongloinhuantruocthue", "tonglnketoantruocthue_bs"), "Tổng lợi nhuận kế toán trước thuế"),
    "IS_CORPORATE_INCOME_TAX": ("income", ("chiphithuethunhapdoanhnghiep", "cpthuetndn"), "Chi phí thuế TNDN"),
    "IS_CURRENT_INCOME_TAX": ("income", ("chiphithuetndnhienhanh", "cpthuetndnhienhanh"), "Chi phí thuế TNDN hiện hành"),
    "IS_DEFERRED_INCOME_TAX": ("income", ("chiphithuetndnhoanlai", "cpthuetndnhoanlai"), "Chi phí thuế TNDN hoãn lại"),
    "IS_NET_PROFIT_AFTER_TAX": ("income", ("loinhuansauthuethunhapdoanhnghiep", "loinhuansauthue", "lnsauthue", "lnstthunhapdn"), "Lợi nhuận sau thuế"),
    "IS_NET_PROFIT_AFTER_TAX_OF_PARENT": ("income", ("loinhuansauthuecuacongtyme", "codongcuacongtyme", "lnsauthuecuachusohuu", "lnstcuacongtyme"), "Lợi nhuận sau thuế của cổ đông công ty mẹ"),
    "IS_MINORITY_INTEREST": ("income", ("loiichcuacodongthieuso_bctn", "loiichcuacodongthieuso"), "Lợi ích cổ đông không kiểm soát (KQKD)"),
    "IS_DEDUCTIONS_FROM_REVENUE": ("income", ("cackhoangiamtrudoanhthu", "cackhoangiamtru"), "Các khoản giảm trừ doanh thu"),
    "IS_OTHER_EXPENSES": ("income", ("chiphikhac", "cpkhac"), "Chi phí khác"),
    # Income statement: banks, more lines
    "IS_FEE_AND_COMMISSION_INCOME": ("income", ("thunhaptuhoatdongdichvu",), "Thu nhập từ hoạt động dịch vụ"),
    "IS_FEE_AND_COMMISSION_EXPENSES": ("income", ("chiphihoatdongdichvu",), "Chi phí hoạt động dịch vụ"),
    "IS_NET_GAIN_FOREIGN_CURRENCY_AND_GOLD": ("income", ("lailothuantuhoaydongkinhdoanhngoaihoivavang", "lailothuantuhoatdongkinhdoanhngoaihoivavang"), "Lãi/lỗ thuần kinh doanh ngoại hối và vàng"),
    "IS_NET_GAIN_TRADING_SECURITIES": ("income", ("lailothuantumuabanchungkhoankinhdoanh",), "Lãi/lỗ thuần mua bán chứng khoán kinh doanh"),
    "IS_NET_GAIN_INVESTMENT_SECURITIES": ("income", ("lailothuantumuabanchungkhoandautu",), "Lãi/lỗ thuần mua bán chứng khoán đầu tư"),
    # Income statement: brokers (CTCK)
    "IS_BROKERAGE_REVENUE": ("income", ("doanhthuhoatdongmoigioick",), "Doanh thu môi giới chứng khoán"),
    "IS_BROKERAGE_EXPENSES": ("income", ("cphoatdongmoigioick",), "Chi phí môi giới chứng khoán"),
    "IS_INTEREST_FROM_LOANS_AND_RECEIVABLES": ("income", ("laitucackhoanchovayvaphaithu",), "Lãi từ các khoản cho vay và phải thu (margin)"),
    "IS_GAIN_FROM_FVTPL": ("income", ("laitucactaisantcfvtpl",), "Lãi từ tài sản tài chính FVTPL"),
    "IS_LOSS_FROM_FVTPL": ("income", ("lotucactaisantcfvtpl",), "Lỗ từ tài sản tài chính FVTPL"),
    "IS_PROPRIETARY_TRADING_EXPENSES": ("income", ("cphoatdongtudoanh",), "Chi phí hoạt động tự doanh"),
    # Income statement: insurers (DNPNT)
    "IS_GROSS_WRITTEN_PREMIUM": ("income", ("phibaohiemgoc",), "Phí bảo hiểm gốc"),
    "IS_NET_PREMIUM_REVENUE": ("income", ("doanhthuphibaohiemthuan",), "Doanh thu phí bảo hiểm thuần"),
    "IS_TOTAL_CLAIMS": ("income", ("tongchiboithuong",), "Tổng chi bồi thường"),
    "IS_INSURANCE_DIRECT_EXPENSES": ("income", ("tongchitructiephdkdbaohiem",), "Tổng chi trực tiếp kinh doanh bảo hiểm"),
    "IS_FINANCIAL_ACTIVITIES_PROFIT": ("income", ("lnhdtaichinh",), "Lợi nhuận hoạt động tài chính"),
    # Income statement: banks (TCTD)
    "IS_INTEREST_INCOME_AND_SIMILAR_INCOME": ("income", ("thunhaplaivacackhoanthunhaptuongtu",), "Thu nhập lãi và các khoản tương tự"),
    "IS_INTEREST_AND_SIMILAR_EXPENSES": ("income", ("chiphilaivacacchiphituongtu",), "Chi phí lãi và các khoản tương tự"),
    "IS_NET_INTEREST_INCOME": ("income", ("thunhaplaithuan",), "Thu nhập lãi thuần"),
    "IS_NET_FEE_AND_COMMISSION_INCOME": ("income", ("laithuantuhoatdongdichvu",), "Lãi thuần từ hoạt động dịch vụ"),
    "IS_TOTAL_OPERATING_INCOME": ("income", ("tongthunhaphoatdong",), "Tổng thu nhập hoạt động"),
    "IS_OPERATING_EXPENSES": ("income", ("chiphihoatdong", "cphoatdong"), "Chi phí hoạt động"),
    "IS_OPERATING_PROFIT_BEFORE_PROVISION_FOR_CREDIT_LOSSES": ("income", ("loinhuanthuantuhdkdtruocchiphiduphongruirotindung",), "Lợi nhuận thuần trước dự phòng rủi ro tín dụng"),
    "IS_PROVISION_FOR_CREDIT_LOSSES": ("income", ("chiphiduphongruirotindung",), "Chi phí dự phòng rủi ro tín dụng"),
    "IS_INCOME_FROM_CAPITAL_CONTRIBUTION_AND_LONG_TERM_INVESTMENTS": ("income", ("thunhaptugopvonmuacophan",), "Thu nhập từ góp vốn, mua cổ phần"),
    # Cash flow statement
    "CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES": ("cash", (
        "luuchuyentienthuantuhoatdongkinhdoanh", "luuchuyentienthuantucachoatdongsxkd",
        "luuchuyenthuantuhoatdongkd", "luuchuyentienthuantuhdkd",
    ), "Lưu chuyển tiền thuần từ hoạt động kinh doanh"),
    "CF_NET_CASH_FLOWS_FROM_INVESTING_ACTIVITIES": ("cash", (
        "luuchuyentienthuantuhoatdongdautu", "luuchuyentuhoatdongdautu", "luuchuyentienthuantuhddautu",
    ), "Lưu chuyển tiền thuần từ hoạt động đầu tư"),
    "CF_NET_CASH_FLOWS_FROM_FINANCING_ACTIVITIES": ("cash", (
        "luuchuyentienthuantusudungvaohoatdongtaichinh", "luuchuyentientuhoatdongtaichinh",
        "luuchuyenthuantuhoatdongtc", "luuchuyentienthuantuhdtaichinh",
    ), "Lưu chuyển tiền thuần từ hoạt động tài chính"),
    "CF_NET_CHANGE_IN_CASH": ("cash", ("luuchuyentienthuantrongnam", "luuchuyentienthuantrongky"), "Lưu chuyển tiền thuần trong kỳ"),
    "CF_PROFIT_BEFORE_TAX": ("cash", ("loinhuanlotruocthue", "lntruocthue", "tonglnketoantruocthue_cf"), "Lợi nhuận trước thuế (đầu báo cáo lưu chuyển tiền tệ)"),
    "CF_DEPRECIATION_AND_AMORTISATION": ("cash", ("khauhaotaisancodinh", "chiphikhauhaotaisancodinh"), "Khấu hao tài sản cố định"),
    "CF_INTEREST_EXPENSE": ("cash", ("chiphilaivay", "cplaivay_cf"), "Chi phí lãi vay (điều chỉnh)"),
    "CF_INTEREST_PAID": ("cash", ("tienlaivaydatra", "chiphilaivacackhoantuongduong"), "Tiền lãi vay đã trả"),
    "CF_CORPORATE_INCOME_TAX_PAID": ("cash", ("thuethunhapdoanhnghiepdanop", "tienchinopthuethunhapdoanhnghiep", "tanggiamthuetndnctckdanop", "thuethunhapdndanop"), "Thuế TNDN đã nộp"),
    "CF_PAYMENTS_FOR_FIXED_ASSETS": ("cash", (
        "tienchidemuasamxaydungtaisancodinh", "tienchimuasamxaydungtscdtaisandaihankhac",
        "tienmuataisancodinhvacactaisandaihankhac", "tienmuataisancodinh",
    ), "Tiền chi mua sắm, xây dựng tài sản cố định"),
    "CF_PROCEEDS_FROM_DISPOSAL_OF_FIXED_ASSETS": ("cash", (
        "tienthudothanhlynhuongbantscdvacactaisandaihankhac", "tienthututhanhlytscdtsdaihankhac",
        "tienthuduoctuthanhlytaisancodinh", "tienthudobantaisancodinh",
    ), "Tiền thu thanh lý tài sản cố định"),
    "CF_LOANS_TO_OTHER_ENTITIES": ("cash", ("tienchichovaymuacaccongcunocuadonvikhac", "tienchichovaymuacaccongcuno"), "Tiền chi cho vay, mua công cụ nợ của đơn vị khác"),
    "CF_COLLECTION_OF_LOANS": ("cash", ("tienthuhoichovaybanlaicongcunocuadonvikhac", "tienthuhoichovaybanlaicongcuno"), "Tiền thu hồi cho vay, bán lại công cụ nợ"),
    "CF_INVESTMENTS_IN_OTHER_ENTITIES": ("cash", ("tienchidautugopvonvaodonvikhac", "tiendautuvaocacdonvikhac"), "Tiền chi đầu tư góp vốn vào đơn vị khác"),
    "CF_INTEREST_AND_DIVIDENDS_RECEIVED": ("cash", ("tienthulaichovaycotucvaloinhuanduocchia", "tienthulaichovaycotucvalnduocchia", "tienthulaichovayvalnduocchia", "cotucvatienlainhanduoc"), "Tiền thu lãi cho vay, cổ tức, lợi nhuận được chia"),
    "CF_PROCEEDS_FROM_ISSUANCE_OF_SHARES": ("cash", ("tienthutuphathanhcophieunhanvongop", "tienthutuphathanhcophieunhanvongopcuachusohuu"), "Tiền thu từ phát hành cổ phiếu, nhận vốn góp"),
    "CF_PROCEEDS_FROM_BORROWINGS": ("cash", ("tienvaynganhandaihannhanduoc", "tienvaynhanduoc", "tienthutudivay"), "Tiền vay nhận được"),
    "CF_REPAYMENT_OF_BORROWINGS": ("cash", ("tienchitranogocvay", "tiendatranovay"), "Tiền trả nợ gốc vay"),
    "CF_DIVIDENDS_PAID": ("cash", ("cotucloinhuandatrachochusohuu", "cotuclndatrachochusohuu", "tientracotuclndatrachochusohuu", "cotucdatra"), "Cổ tức, lợi nhuận đã trả cho chủ sở hữu"),
    "CF_PROFIT_BEFORE_WORKING_CAPITAL_CHANGES": ("cash", ("loinhuanlotuhoatdongkinhdoanhtruocthaydoivonluudong", "lntuhoatdongkdtruocthaydoivonluudong", "lntuhdkdtruocthaydoivld"), "Lợi nhuận kinh doanh trước thay đổi vốn lưu động"),
    "CF_PROVISIONS": ("cash", ("cackhoanduphong", "cackhoandp"), "Các khoản dự phòng (điều chỉnh)"),
    "CF_CHANGE_IN_RECEIVABLES": ("cash", ("tanggiamcackhoanphaithu", "tgcackhoanphaithu"), "Tăng/giảm các khoản phải thu"),
    "CF_CHANGE_IN_INVENTORIES": ("cash", ("tanggiamhangtonkho", "tghangtonkho"), "Tăng/giảm hàng tồn kho"),
    "CF_CHANGE_IN_PAYABLES": ("cash", ("tanggiamcackhoanphaitrakhonggomlaivaythuetndnphaitra", "tanggiamcackhoanphaitrakhongkelaivayphaitrathuethunhapdn", "tgcackhoanphaitrakhongkelaivay"), "Tăng/giảm các khoản phải trả"),
    "CF_CHANGE_IN_PREPAID_EXPENSES": ("cash", ("tanggiamchiphitratruoc", "tanggiamcptratruoc", "tgchiphitratruoc"), "Tăng/giảm chi phí trả trước"),
    "CF_PROCEEDS_FROM_DIVESTMENTS": ("cash", ("tienthudobancackhoandautugopvonvaodonvikhac", "tienthutuviecbancackhoandautuvaodoanhnghiepkhac", "tienthuhoivongopvaodonvikhac"), "Tiền thu hồi đầu tư góp vốn vào đơn vị khác"),
    "CF_CHANGE_IN_LOANS_TO_CUSTOMERS": ("cash", ("tanggiamcackhoanchovaykhachhang",), "Tăng/giảm cho vay khách hàng"),
    "CF_CHANGE_IN_CUSTOMER_DEPOSITS": ("cash", ("tanggiamtienguicuakhachhang",), "Tăng/giảm tiền gửi của khách hàng"),
    "CF_INTEREST_RECEIVED": ("cash", ("thunhaplaivacackhoantuongduong",), "Thu nhập lãi và các khoản tương tự nhận được"),
    "CF_EFFECT_OF_EXCHANGE_RATE_CHANGES": ("cash", ("anhhuongcuathaydoitygiahoidoaiquydoingoaite", "anhhuongcuachenhlechtygia", "anhhuongcuathaydoitygiahoidoai"), "Ảnh hưởng của thay đổi tỷ giá"),
    "CF_CASH_AT_BEGINNING": ("cash", ("tienvatuongduongtiendaunam", "tienvatuongduongtiendauky", "tienvacackhoantuongduongtiendauky"), "Tiền và tương đương tiền đầu kỳ"),
    "CF_CASH_AT_END": ("cash", ("tienvatuongduongtiencuoinam", "tienvatuongduongtiencuoiky", "tienvacackhoantuongduongtiencuoiky"), "Tiền và tương đương tiền cuối kỳ"),
}

COM_TYPES = ("dn", "tctd", "ctck", "dnpnt")


def finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _ascii(text: str | None) -> str:
    return unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()


def com_type_for_industry(industry: str | None) -> str:
    """Statement template from the SSI/ICB industry name."""
    sector = _ascii(industry)
    if "ngan hang" in sector or "bank" in sector:
        return "tctd"
    if "chung khoan" in sector or "securities" in sector or "brokerage" in sector:
        return "ctck"
    if "bao hiem" in sector or "insurance" in sector:
        return "dnpnt"
    return "dn"


# FHSC keys that only one statement template carries (checked on the provider
# rows of ACB, SSI, BVH and VNM, release 20261222T163220Z-9e7a4d1d).
TEMPLATE_MARKERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("tctd", ("thunhaplaithuan", "chiphiduphongruirotindung", "tienguicuakhachhang")),
    ("ctck", ("doanhthuhoatdongmoigioick", "laitucactaisantcfvtpl", "taisantcfvtpl")),
    ("dnpnt", ("phibaohiemgoc", "doanhthuphibaohiemthuan", "duphongnghiepvubaohiem")),
)


def com_type_from_rows(rows: Iterable[dict[str, Any]]) -> str | None:
    """Statement template read from the provider's own line keys; ``None`` if no
    marker is present (then fall back to ``com_type_for_industry``)."""
    keys = {key for row in rows for key, value in row.items() if finite(value) is not None}
    for template, markers in TEMPLATE_MARKERS:
        if any(marker in keys for marker in markers):
            return template
    return "dn" if keys else None


def year_end_balances(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Annual balance-sheet rows from quarter-4 rows: a year-end balance is the
    balance at the end of its fourth quarter. Input and output are long rows."""
    return [
        {"period": row["period"][:4], "id": row["id"], "value": row["value"]}
        for row in rows if str(row.get("period", "")).endswith("-Q4")
    ]


def period_of(row: dict[str, Any], *, annual: bool = False) -> str | None:
    year = finite(row.get("year"))
    if year is None or int(year) != year or not 1990 <= year <= 2100:
        return None
    if annual:
        return str(int(year))
    quarter = finite(row.get("quarter"))
    if quarter is None or int(quarter) != quarter or not 1 <= quarter <= 4:
        return None
    return f"{int(year)}-Q{int(quarter)}"


_ITEM_PERIOD = re.compile(r"^(\d{4})[-/]?Q([1-4])$")


def is_item_row(row: dict[str, Any]) -> bool:
    """SSI's own history bootstrap stores one line item per record
    (``item_id``, ``item_value``, ``report_period``) instead of FHSC's wide
    quarter record; its ``item_id`` already is the canonical code."""
    return row.get("item_id") is not None and "item_value" in row


# The bootstrap names a few lines differently from FHSC's canonical codes.
ITEM_ALIASES = {
    "IS_PROFIT_AFTER_TAX_FOR_SHAREHOLDERS_OF_PARENT_COMPANY": "IS_NET_PROFIT_AFTER_TAX_OF_PARENT",
}


def _expand_items(rows: Iterable[dict[str, Any]], statement: str, seen: set[tuple[str, str]]) -> list[dict[str, Any]]:
    out = []
    for row in rows:
        code = str(row.get("item_id") or "")
        code = ITEM_ALIASES.get(code, code)
        match = _ITEM_PERIOD.match(str(row.get("report_period") or row.get("period") or "").strip().upper())
        number = finite(row.get("item_value"))
        if not match or number is None or code not in FIELDS or FIELDS[code][0] != statement:
            continue
        period = f"{match.group(1)}-Q{match.group(2)}"
        if (period, code) not in seen:
            seen.add((period, code))
            out.append({"period": period, "id": code, "value": number})
    return out


def expand(rows: Iterable[dict[str, Any]], statement: str, *, annual: bool = False) -> list[dict[str, Any]]:
    """Wide FHSC records (and the bootstrap's one-item records, quarterly) to
    long ``{period, id, value}`` rows of one statement."""
    if statement not in STATEMENTS:
        raise ValueError(f"SSI_QUANT_STATEMENT_INVALID:{statement}")
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    rows = list(rows)
    if not annual:
        out.extend(_expand_items((row for row in rows if is_item_row(row)), statement, seen))
    for row in rows:
        if is_item_row(row):
            continue
        period = period_of(row, annual=annual)
        if period is None:
            continue
        for code, (kind, keys, _meaning) in FIELDS.items():
            if kind != statement or (period, code) in seen:
                continue
            number = next((found for key in keys if (found := finite(row.get(key))) is not None), None)
            if number is not None:
                seen.add((period, code))
                out.append({"period": period, "id": code, "value": number})
    return sorted(out, key=lambda item: (item["period"], item["id"]))


def unmapped_keys(rows: Iterable[dict[str, Any]], statement: str) -> list[str]:
    """Provider keys with a value that no canonical code reads (coverage audit)."""
    used = {key for kind, keys, _ in FIELDS.values() if kind == statement for key in keys}
    keys: set[str] = set()
    for row in rows:
        for key, value in row.items():
            if key not in used and key not in ("year", "quarter") and finite(value) not in (None, 0.0):
                keys.add(key)
    return sorted(keys)
