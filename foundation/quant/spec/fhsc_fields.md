# FHSC → mã dòng báo cáo chuẩn của SSI

Code: `scripts/ssi_quant/fhsc_fields.py` (bảng `FIELDS`). Bảng dưới đây **sinh từ code**; sửa code trước, rồi sinh lại.

## 1. Nguyên tắc

- FHSC (endpoint báo cáo trực tiếp của SSI) trả mỗi kỳ một bản ghi rộng, khóa là tiếng Việt không dấu
  (`tongcongtaisan` = tổng cộng tài sản). SSI đặt cho mỗi dòng một **mã chuẩn** (`BS_TOTAL_ASSETS`) để công thức
  trong `fa.md` dùng chung cho 4 mẫu báo cáo.
- Bảng do SSI tự viết theo ý nghĩa từng khóa, kiểm trên dữ liệu thật của 4 mẫu (DN, TCTD, CTCK, DNPNT);
  **không** chép từ gói của nhà cung cấp nào (ADR-034).
- Nhiều khóa cho một mã: thử theo thứ tự, lấy giá trị hữu hạn đầu tiên (các mẫu báo cáo đặt tên khác nhau).
- **Dấu giữ nguyên** như nhà cung cấp gửi (FHSC ghi phần lớn chi phí của ngân hàng, CTCK, bảo hiểm là số âm);
  công thức dùng `mag(…)` khi dấu không mang nghĩa.
- Bảng cân đối năm = số cuối quý 4 (`year_end_balances`). Mẫu báo cáo đọc từ khóa riêng của từng mẫu
  (`com_type_from_rows`, `TEMPLATE_MARKERS`), thiếu thì theo tên ngành (`com_type_for_industry`).
- `unmapped_keys(rows, statement)` liệt kê khóa có số mà chưa mã nào đọc — dùng để rà độ phủ khi FHSC đổi.

## 2. Bảng mã (154 mã)

Cột **FA**: ✓ khi `fa.py` dùng mã này.

### Bảng cân đối kế toán (75)

| Mã | Ý nghĩa | Khóa FHSC (theo thứ tự ưu tiên) | FA |
|---|---|---|---|
| `BS_TOTAL_ASSETS` | Tổng tài sản | `tongcongtaisan`, `tongtaisan` | ✓ |
| `BS_TOTAL_LIABILITIES` | Nợ phải trả | `nophaitra`, `tongnophaitra` | ✓ |
| `BS_EQUITY` | Vốn chủ sở hữu (gồm cổ đông không kiểm soát) | `vonchusohuu`, `vonchusohuu_tong` | ✓ |
| `BS_MINORITY_INTEREST` | Lợi ích cổ đông không kiểm soát | `loiichcodongkhongkiemsoat`, `loiichcuacodongthieuso_bs` | ✓ |
| `BS_SHORT_TERM_ASSETS` | Tài sản ngắn hạn | `taisannganhan` | ✓ |
| `BS_LONG_TERM_ASSETS` | Tài sản dài hạn | `taisandaihan` |  |
| `BS_SHORT_TERM_LIABILITIES` | Nợ ngắn hạn | `nonganhan` | ✓ |
| `BS_LONG_TERM_LIABILITIES` | Nợ dài hạn | `nodaihan` |  |
| `BS_CASH_AND_CASH_EQUIVALENTS` | Tiền và tương đương tiền | `tienvacackhoantuongduongtien` | ✓ |
| `BS_CASH` | Tiền (ngân hàng: tiền mặt, vàng bạc, đá quý) | `tien`, `tienmatvangbacdaquy` | ✓ |
| `BS_CASH_EQUIVALENTS` | Các khoản tương đương tiền | `cackhoantuongduongtien` |  |
| `BS_SHORT_TERM_INVESTMENTS` | Đầu tư tài chính ngắn hạn | `cackhoandaututaichinhnganhan` | ✓ |
| `BS_HELD_TO_MATURITY_SHORT_TERM` | Đầu tư nắm giữ đến ngày đáo hạn ngắn hạn | `dautunamgiudenngaydaohan_dttcnh`, `dautugiudenngaydaohan` | ✓ |
| `BS_TRADING_SECURITIES` | Chứng khoán kinh doanh | `chungkhoankinhdoanh`, `chungkhoankd` | ✓ |
| `BS_LONG_TERM_INVESTMENTS` | Đầu tư tài chính dài hạn | `daututaichinhdaihan`, `cackhoandaututaichinhdaihan`, `taisantcdaihan` |  |
| `BS_INVESTMENTS_IN_ASSOCIATES` | Đầu tư vào công ty liên kết, liên doanh | `dautuvaocongtylienketliendoanh`, `gopvonliendoanh` | ✓ |
| `BS_FVTPL_FINANCIAL_ASSETS` | Tài sản tài chính FVTPL (công ty chứng khoán) | `taisantcfvtpl` | ✓ |
| `BS_AFS_FINANCIAL_ASSETS` | Tài sản tài chính sẵn sàng để bán AFS | `cackhoantcsansangdebanafs` |  |
| `BS_SHORT_TERM_RECEIVABLES` | Phải thu ngắn hạn | `cackhoanphaithunganhan`, `tongcackhoanphaithunganhan` | ✓ |
| `BS_SHORT_TERM_TRADE_RECEIVABLES` | Phải thu khách hàng ngắn hạn | `phaithukhachhang` | ✓ |
| `BS_LONG_TERM_RECEIVABLES` | Phải thu dài hạn | `cackhoanphaithudaihan` |  |
| `BS_PREPAYMENTS_TO_SUPPLIERS` | Trả trước cho người bán | `tratruocchonguoiban` |  |
| `BS_INVENTORIES` | Hàng tồn kho, thuần (sau dự phòng) | `hangtonkho_tong`, `hangtonkhorong` | ✓ |
| `BS_INVENTORIES_GROSS` | Hàng tồn kho, giá gốc | `hangtonkho` | ✓ |
| `BS_INVENTORY_PROVISION` | Dự phòng giảm giá hàng tồn kho | `duphonggiamgiahangtonkho` |  |
| `BS_SHORT_TERM_TRADE_PAYABLES` | Phải trả người bán ngắn hạn | `phaitranguoibannganhan`, `phaitranhacungcapnganhan`, `phaitranguoiban` | ✓ |
| `BS_ADVANCES_FROM_CUSTOMERS` | Người mua trả tiền trước | `nguoimuatratientruocnganhan`, `nguoimuatratientruoc` |  |
| `BS_FIXED_ASSETS` | Tài sản cố định | `taisancodinh` | ✓ |
| `BS_TANGIBLE_FIXED_ASSETS` | Tài sản cố định hữu hình | `taisancodinhhuuhinh` |  |
| `BS_INTANGIBLE_FIXED_ASSETS` | Tài sản cố định vô hình | `taisancodinhvohinh` |  |
| `BS_CAPITAL_CONSTRUCTION_IN_PROGRESS` | Xây dựng cơ bản dở dang | `chiphixaydungcobandodang`, `cpxaydungcobandodang` | ✓ |
| `BS_INVESTMENT_PROPERTIES` | Bất động sản đầu tư | `batdongsandautu` |  |
| `BS_GOODWILL` | Lợi thế thương mại | `loithethuongmai` |  |
| `BS_SHORT_TERM_BORROWINGS` | Vay và nợ thuê tài chính ngắn hạn | `vayvanothuetaichinhnganhan`, `vayvanothuetcnganhan`, `vaynganhan` | ✓ |
| `BS_LONG_TERM_BORROWINGS` | Vay và nợ thuê tài chính dài hạn | `vayvanothuetaichinhdaihan`, `vayvanothuetcdaihan`, `vaydaihan` | ✓ |
| `BS_OWNERS_CAPITAL` | Vốn góp của chủ sở hữu (vốn điều lệ) | `vongopcuachusohuu`, `vondieule`, `vongop` |  |
| `BS_SHARE_PREMIUM` | Thặng dư vốn cổ phần | `thangduvoncophan` |  |
| `BS_TREASURY_SHARES` | Cổ phiếu quỹ | `cophieuquy` |  |
| `BS_RETAINED_EARNINGS` | Lợi nhuận sau thuế chưa phân phối | `loinhuansauthuechuaphanphoi`, `lnsauthuechuaphanphoi`, `lnstchuaphanphoi`, `loinhuanchuaphanphoi` | ✓ |
| `BS_LOANS` | Cho vay khách hàng (ngân hàng); cho vay ký quỹ (công ty chứng khoán) | `chovaykhachhang`, `cackhoanchovay` | ✓ |
| `BS_LOANS_NET` | Cho vay khách hàng, thuần | `chovaykhachhangrong` |  |
| `BS_PROVISION_LOANS_TO_CUSTOMERS` | Dự phòng rủi ro cho vay khách hàng | `duphongruirochovaykhachhang` | ✓ |
| `BS_CUSTOMER_DEPOSITS` | Tiền gửi của khách hàng | `tienguicuakhachhang` | ✓ |
| `BS_INTEREST_AND_FEE_RECEIVABLES` | Các khoản lãi, phí phải thu | `cackhoanlaiphiphaithu` | ✓ |
| `BS_DEPOSITS_AT_STATE_BANK` | Tiền gửi tại Ngân hàng Nhà nước | `tienguitainganhangnhanuoc` | ✓ |
| `BS_DEPOSITS_AND_LOANS_TO_OTHER_CREDIT_INSTITUTIONS` | Tiền gửi và cho vay các TCTD khác | `tienguivachovaycactctdkhac` | ✓ |
| `BS_INVESTMENT_SECURITIES` | Chứng khoán đầu tư | `chungkhoandautu` | ✓ |
| `BS_DEPOSITS_AND_BORROWINGS_FROM_OTHER_CREDIT_INSTITUTIONS` | Tiền gửi và vay các TCTD khác | `tienguivavaycactochuctindungkhac` | ✓ |
| `BS_VALUABLE_PAPERS_ISSUED` | Phát hành giấy tờ có giá | `phathanhgiaytocogia` | ✓ |
| `BS_GOVERNMENT_AND_STATE_BANK_DEBTS` | Các khoản nợ Chính phủ và NHNN | `cackhoannochinhphuvanhnn` | ✓ |
| `BS_TOTAL_RESOURCES` | Tổng nguồn vốn (= tổng tài sản) | `tongcongnguonvon`, `tongnguonvon`, `nophaitravavonchusohuu` |  |
| `BS_OTHER_SHORT_TERM_RECEIVABLES` | Phải thu ngắn hạn khác | `cackhoanphaithukhac` |  |
| `BS_SHORT_TERM_PREPAYMENTS` | Chi phí trả trước ngắn hạn | `chiphitratruocnganhan`, `cptratruocnganhan` |  |
| `BS_LONG_TERM_PREPAYMENTS` | Chi phí trả trước dài hạn | `chiphitratruocdaihan`, `cptratruocdaihan` |  |
| `BS_LONG_TERM_ASSETS_IN_PROGRESS` | Tài sản dở dang dài hạn | `taisandodangdaihan` |  |
| `BS_HELD_TO_MATURITY_LONG_TERM` | Đầu tư nắm giữ đến ngày đáo hạn dài hạn | `dautunamgiudenngaydaohan_dttcdh`, `dautudaihangiudenngaydaohan` |  |
| `BS_DEFERRED_TAX_ASSETS` | Tài sản thuế thu nhập hoãn lại | `taisanthuethunhaphoanlai`, `taisanthuetndnhoanlai` |  |
| `BS_DEFERRED_TAX_LIABILITIES` | Thuế thu nhập hoãn lại phải trả | `thuethunhaphoanlaiphaitra` |  |
| `BS_TAXES_PAYABLE` | Thuế và các khoản phải nộp Nhà nước | `thuevacackhoanphainopnhanuoc` |  |
| `BS_PAYABLES_TO_EMPLOYEES` | Phải trả người lao động | `phaitranguoilaodong` |  |
| `BS_SHORT_TERM_ACCRUED_EXPENSES` | Chi phí phải trả ngắn hạn | `chiphiphaitranganhan`, `cpphaitranganhan`, `chiphiphaitra` |  |
| `BS_SHORT_TERM_UNEARNED_REVENUE` | Doanh thu chưa thực hiện ngắn hạn | `doanhthuchuathuchiennganhan` |  |
| `BS_BONUS_AND_WELFARE_FUND` | Quỹ khen thưởng, phúc lợi | `quykhenthuongphucloi` |  |
| `BS_INVESTMENT_AND_DEVELOPMENT_FUND` | Quỹ đầu tư phát triển | `quydautuphattrien` |  |
| `BS_LOANS_TO_OTHER_CREDIT_INSTITUTIONS` | Cho vay các TCTD khác | `chovaycactctdkhac` |  |
| `BS_DEPOSITS_AT_OTHER_CREDIT_INSTITUTIONS` | Tiền, vàng gửi tại các TCTD khác | `tienvangguitaitctdkhac` |  |
| `BS_DEPOSITS_FROM_OTHER_CREDIT_INSTITUTIONS` | Tiền gửi của các TCTD khác | `tienguicuacactctdkhac` |  |
| `BS_BORROWINGS_FROM_OTHER_CREDIT_INSTITUTIONS` | Vay các TCTD khác | `vaycactctdkhac` |  |
| `BS_AVAILABLE_FOR_SALE_SECURITIES` | Chứng khoán đầu tư sẵn sàng để bán | `chungkhoandautusansangdeban` |  |
| `BS_HELD_TO_MATURITY_SECURITIES` | Chứng khoán đầu tư giữ đến ngày đáo hạn | `chungkhoandautugiudenngaydaohan` |  |
| `BS_INTEREST_AND_FEE_PAYABLES` | Các khoản lãi, phí phải trả | `cackhoanlaiphiphaitra` |  |
| `BS_CREDIT_INSTITUTION_CAPITAL` | Vốn của tổ chức tín dụng | `voncuatochuctindung` |  |
| `BS_CREDIT_INSTITUTION_FUNDS` | Quỹ của tổ chức tín dụng | `quycuatochuctindung` |  |
| `BS_INSURANCE_TECHNICAL_RESERVES` | Dự phòng nghiệp vụ bảo hiểm | `duphongnghiepvubaohiem` |  |
| `BS_REINSURANCE_ASSETS` | Tài sản tái bảo hiểm | `taisantaibaohiem` |  |

### Kết quả kinh doanh (47)

| Mã | Ý nghĩa | Khóa FHSC (theo thứ tự ưu tiên) | FA |
|---|---|---|---|
| `IS_NET_REVENUE` | Doanh thu thuần | `doanhthuthuanvebanhangvacungcapdichvu`, `doanhthuhoatdong`, `doanhthuthuan` | ✓ |
| `IS_GROSS_REVENUE` | Doanh thu gộp | `doanhthubanhangvacungcapdichvu`, `doanhthuphibaohiem` |  |
| `IS_COST_OF_GOODS_SOLD` | Giá vốn hàng bán | `giavonhangban` | ✓ |
| `IS_GROSS_PROFIT` | Lợi nhuận gộp | `loinhuangopvebanhangvacungcapdichvu`, `lngop` | ✓ |
| `IS_FINANCIAL_INCOME` | Doanh thu hoạt động tài chính | `doanhthuhoatdongtaichinh`, `doanhthuhdtaichinh`, `doanhthuhoatdongtc` | ✓ |
| `IS_FINANCIAL_EXPENSES` | Chi phí tài chính | `chiphitaichinh`, `cptc` |  |
| `IS_INTEREST_EXPENSES` | Chi phí lãi vay | `trongdochiphilaivay`, `cplaivay_pl` | ✓ |
| `IS_SELLING_EXPENSES` | Chi phí bán hàng | `chiphibanhang` | ✓ |
| `IS_GENERAL_AND_ADMINISTRATIVE_EXPENSES` | Chi phí quản lý doanh nghiệp | `chiphiquanlydoanhnghiep`, `chiphiquanlydn`, `cpql` | ✓ |
| `IS_OPERATING_PROFIT` | Lợi nhuận thuần từ hoạt động kinh doanh | `loinhuanthuantuhoatdongkinhdoanh`, `lnthuantuhdkd`, `ketquahoatdongkd` |  |
| `IS_OTHER_INCOME` | Thu nhập khác | `thunhapkhac`, `thunhaptuhoatdongkhac` |  |
| `IS_OTHER_PROFIT` | Lợi nhuận khác | `loinhuankhac`, `lnkhac`, `lailothuantuhoatdongkhac` | ✓ |
| `IS_SHARE_OF_ASSOCIATES_AND_JOINT_VENTURES_RESULT` | Lãi/lỗ công ty liên doanh, liên kết | `phanlailohoaclotrongcongtyliendoanhlienket`, `lailotucongtyliendoanhlienket` | ✓ |
| `IS_PROFIT_BEFORE_TAX` | Tổng lợi nhuận kế toán trước thuế | `tongloinhuanketoantruocthue`, `tonglnketoantruocthue`, `tongloinhuantruocthue`, `tonglnketoantruocthue_bs` | ✓ |
| `IS_CORPORATE_INCOME_TAX` | Chi phí thuế TNDN | `chiphithuethunhapdoanhnghiep`, `cpthuetndn` |  |
| `IS_CURRENT_INCOME_TAX` | Chi phí thuế TNDN hiện hành | `chiphithuetndnhienhanh`, `cpthuetndnhienhanh` |  |
| `IS_DEFERRED_INCOME_TAX` | Chi phí thuế TNDN hoãn lại | `chiphithuetndnhoanlai`, `cpthuetndnhoanlai` |  |
| `IS_NET_PROFIT_AFTER_TAX` | Lợi nhuận sau thuế | `loinhuansauthuethunhapdoanhnghiep`, `loinhuansauthue`, `lnsauthue`, `lnstthunhapdn` | ✓ |
| `IS_NET_PROFIT_AFTER_TAX_OF_PARENT` | Lợi nhuận sau thuế của cổ đông công ty mẹ | `loinhuansauthuecuacongtyme`, `codongcuacongtyme`, `lnsauthuecuachusohuu`, `lnstcuacongtyme` | ✓ |
| `IS_MINORITY_INTEREST` | Lợi ích cổ đông không kiểm soát (KQKD) | `loiichcuacodongthieuso_bctn`, `loiichcuacodongthieuso` |  |
| `IS_DEDUCTIONS_FROM_REVENUE` | Các khoản giảm trừ doanh thu | `cackhoangiamtrudoanhthu`, `cackhoangiamtru` |  |
| `IS_OTHER_EXPENSES` | Chi phí khác | `chiphikhac`, `cpkhac` |  |
| `IS_FEE_AND_COMMISSION_INCOME` | Thu nhập từ hoạt động dịch vụ | `thunhaptuhoatdongdichvu` |  |
| `IS_FEE_AND_COMMISSION_EXPENSES` | Chi phí hoạt động dịch vụ | `chiphihoatdongdichvu` |  |
| `IS_NET_GAIN_FOREIGN_CURRENCY_AND_GOLD` | Lãi/lỗ thuần kinh doanh ngoại hối và vàng | `lailothuantuhoaydongkinhdoanhngoaihoivavang`, `lailothuantuhoatdongkinhdoanhngoaihoivavang` |  |
| `IS_NET_GAIN_TRADING_SECURITIES` | Lãi/lỗ thuần mua bán chứng khoán kinh doanh | `lailothuantumuabanchungkhoankinhdoanh` |  |
| `IS_NET_GAIN_INVESTMENT_SECURITIES` | Lãi/lỗ thuần mua bán chứng khoán đầu tư | `lailothuantumuabanchungkhoandautu` |  |
| `IS_BROKERAGE_REVENUE` | Doanh thu môi giới chứng khoán | `doanhthuhoatdongmoigioick` |  |
| `IS_BROKERAGE_EXPENSES` | Chi phí môi giới chứng khoán | `cphoatdongmoigioick` |  |
| `IS_INTEREST_FROM_LOANS_AND_RECEIVABLES` | Lãi từ các khoản cho vay và phải thu (margin) | `laitucackhoanchovayvaphaithu` |  |
| `IS_GAIN_FROM_FVTPL` | Lãi từ tài sản tài chính FVTPL | `laitucactaisantcfvtpl` |  |
| `IS_LOSS_FROM_FVTPL` | Lỗ từ tài sản tài chính FVTPL | `lotucactaisantcfvtpl` |  |
| `IS_PROPRIETARY_TRADING_EXPENSES` | Chi phí hoạt động tự doanh | `cphoatdongtudoanh` |  |
| `IS_GROSS_WRITTEN_PREMIUM` | Phí bảo hiểm gốc | `phibaohiemgoc` |  |
| `IS_NET_PREMIUM_REVENUE` | Doanh thu phí bảo hiểm thuần | `doanhthuphibaohiemthuan` |  |
| `IS_TOTAL_CLAIMS` | Tổng chi bồi thường | `tongchiboithuong` |  |
| `IS_INSURANCE_DIRECT_EXPENSES` | Tổng chi trực tiếp kinh doanh bảo hiểm | `tongchitructiephdkdbaohiem` |  |
| `IS_FINANCIAL_ACTIVITIES_PROFIT` | Lợi nhuận hoạt động tài chính | `lnhdtaichinh` |  |
| `IS_INTEREST_INCOME_AND_SIMILAR_INCOME` | Thu nhập lãi và các khoản tương tự | `thunhaplaivacackhoanthunhaptuongtu` | ✓ |
| `IS_INTEREST_AND_SIMILAR_EXPENSES` | Chi phí lãi và các khoản tương tự | `chiphilaivacacchiphituongtu` | ✓ |
| `IS_NET_INTEREST_INCOME` | Thu nhập lãi thuần | `thunhaplaithuan` | ✓ |
| `IS_NET_FEE_AND_COMMISSION_INCOME` | Lãi thuần từ hoạt động dịch vụ | `laithuantuhoatdongdichvu` |  |
| `IS_TOTAL_OPERATING_INCOME` | Tổng thu nhập hoạt động | `tongthunhaphoatdong` | ✓ |
| `IS_OPERATING_EXPENSES` | Chi phí hoạt động | `chiphihoatdong`, `cphoatdong` | ✓ |
| `IS_OPERATING_PROFIT_BEFORE_PROVISION_FOR_CREDIT_LOSSES` | Lợi nhuận thuần trước dự phòng rủi ro tín dụng | `loinhuanthuantuhdkdtruocchiphiduphongruirotindung` | ✓ |
| `IS_PROVISION_FOR_CREDIT_LOSSES` | Chi phí dự phòng rủi ro tín dụng | `chiphiduphongruirotindung` | ✓ |
| `IS_INCOME_FROM_CAPITAL_CONTRIBUTION_AND_LONG_TERM_INVESTMENTS` | Thu nhập từ góp vốn, mua cổ phần | `thunhaptugopvonmuacophan` | ✓ |

### Lưu chuyển tiền tệ (32)

| Mã | Ý nghĩa | Khóa FHSC (theo thứ tự ưu tiên) | FA |
|---|---|---|---|
| `CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES` | Lưu chuyển tiền thuần từ hoạt động kinh doanh | `luuchuyentienthuantuhoatdongkinhdoanh`, `luuchuyentienthuantucachoatdongsxkd`, `luuchuyenthuantuhoatdongkd`, `luuchuyentienthuantuhdkd` | ✓ |
| `CF_NET_CASH_FLOWS_FROM_INVESTING_ACTIVITIES` | Lưu chuyển tiền thuần từ hoạt động đầu tư | `luuchuyentienthuantuhoatdongdautu`, `luuchuyentuhoatdongdautu`, `luuchuyentienthuantuhddautu` | ✓ |
| `CF_NET_CASH_FLOWS_FROM_FINANCING_ACTIVITIES` | Lưu chuyển tiền thuần từ hoạt động tài chính | `luuchuyentienthuantusudungvaohoatdongtaichinh`, `luuchuyentientuhoatdongtaichinh`, `luuchuyenthuantuhoatdongtc`, `luuchuyentienthuantuhdtaichinh` |  |
| `CF_NET_CHANGE_IN_CASH` | Lưu chuyển tiền thuần trong kỳ | `luuchuyentienthuantrongnam`, `luuchuyentienthuantrongky` |  |
| `CF_PROFIT_BEFORE_TAX` | Lợi nhuận trước thuế (đầu báo cáo lưu chuyển tiền tệ) | `loinhuanlotruocthue`, `lntruocthue`, `tonglnketoantruocthue_cf` |  |
| `CF_DEPRECIATION_AND_AMORTISATION` | Khấu hao tài sản cố định | `khauhaotaisancodinh`, `chiphikhauhaotaisancodinh` | ✓ |
| `CF_INTEREST_EXPENSE` | Chi phí lãi vay (điều chỉnh) | `chiphilaivay`, `cplaivay_cf` |  |
| `CF_INTEREST_PAID` | Tiền lãi vay đã trả | `tienlaivaydatra`, `chiphilaivacackhoantuongduong` | ✓ |
| `CF_CORPORATE_INCOME_TAX_PAID` | Thuế TNDN đã nộp | `thuethunhapdoanhnghiepdanop`, `tienchinopthuethunhapdoanhnghiep`, `tanggiamthuetndnctckdanop`, `thuethunhapdndanop` | ✓ |
| `CF_PAYMENTS_FOR_FIXED_ASSETS` | Tiền chi mua sắm, xây dựng tài sản cố định | `tienchidemuasamxaydungtaisancodinh`, `tienchimuasamxaydungtscdtaisandaihankhac`, `tienmuataisancodinhvacactaisandaihankhac`, `tienmuataisancodinh` | ✓ |
| `CF_PROCEEDS_FROM_DISPOSAL_OF_FIXED_ASSETS` | Tiền thu thanh lý tài sản cố định | `tienthudothanhlynhuongbantscdvacactaisandaihankhac`, `tienthututhanhlytscdtsdaihankhac`, `tienthuduoctuthanhlytaisancodinh`, `tienthudobantaisancodinh` | ✓ |
| `CF_LOANS_TO_OTHER_ENTITIES` | Tiền chi cho vay, mua công cụ nợ của đơn vị khác | `tienchichovaymuacaccongcunocuadonvikhac`, `tienchichovaymuacaccongcuno` | ✓ |
| `CF_COLLECTION_OF_LOANS` | Tiền thu hồi cho vay, bán lại công cụ nợ | `tienthuhoichovaybanlaicongcunocuadonvikhac`, `tienthuhoichovaybanlaicongcuno` | ✓ |
| `CF_INVESTMENTS_IN_OTHER_ENTITIES` | Tiền chi đầu tư góp vốn vào đơn vị khác | `tienchidautugopvonvaodonvikhac`, `tiendautuvaocacdonvikhac` |  |
| `CF_INTEREST_AND_DIVIDENDS_RECEIVED` | Tiền thu lãi cho vay, cổ tức, lợi nhuận được chia | `tienthulaichovaycotucvaloinhuanduocchia`, `tienthulaichovaycotucvalnduocchia`, `tienthulaichovayvalnduocchia`, `cotucvatienlainhanduoc` |  |
| `CF_PROCEEDS_FROM_ISSUANCE_OF_SHARES` | Tiền thu từ phát hành cổ phiếu, nhận vốn góp | `tienthutuphathanhcophieunhanvongop`, `tienthutuphathanhcophieunhanvongopcuachusohuu` | ✓ |
| `CF_PROCEEDS_FROM_BORROWINGS` | Tiền vay nhận được | `tienvaynganhandaihannhanduoc`, `tienvaynhanduoc`, `tienthutudivay` | ✓ |
| `CF_REPAYMENT_OF_BORROWINGS` | Tiền trả nợ gốc vay | `tienchitranogocvay`, `tiendatranovay` | ✓ |
| `CF_DIVIDENDS_PAID` | Cổ tức, lợi nhuận đã trả cho chủ sở hữu | `cotucloinhuandatrachochusohuu`, `cotuclndatrachochusohuu`, `tientracotuclndatrachochusohuu`, `cotucdatra` | ✓ |
| `CF_PROFIT_BEFORE_WORKING_CAPITAL_CHANGES` | Lợi nhuận kinh doanh trước thay đổi vốn lưu động | `loinhuanlotuhoatdongkinhdoanhtruocthaydoivonluudong`, `lntuhoatdongkdtruocthaydoivonluudong`, `lntuhdkdtruocthaydoivld` |  |
| `CF_PROVISIONS` | Các khoản dự phòng (điều chỉnh) | `cackhoanduphong`, `cackhoandp` |  |
| `CF_CHANGE_IN_RECEIVABLES` | Tăng/giảm các khoản phải thu | `tanggiamcackhoanphaithu`, `tgcackhoanphaithu` |  |
| `CF_CHANGE_IN_INVENTORIES` | Tăng/giảm hàng tồn kho | `tanggiamhangtonkho`, `tghangtonkho` |  |
| `CF_CHANGE_IN_PAYABLES` | Tăng/giảm các khoản phải trả | `tanggiamcackhoanphaitrakhonggomlaivaythuetndnphaitra`, `tanggiamcackhoanphaitrakhongkelaivayphaitrathuethunhapdn`, `tgcackhoanphaitrakhongkelaivay` |  |
| `CF_CHANGE_IN_PREPAID_EXPENSES` | Tăng/giảm chi phí trả trước | `tanggiamchiphitratruoc`, `tanggiamcptratruoc`, `tgchiphitratruoc` |  |
| `CF_PROCEEDS_FROM_DIVESTMENTS` | Tiền thu hồi đầu tư góp vốn vào đơn vị khác | `tienthudobancackhoandautugopvonvaodonvikhac`, `tienthutuviecbancackhoandautuvaodoanhnghiepkhac`, `tienthuhoivongopvaodonvikhac` |  |
| `CF_CHANGE_IN_LOANS_TO_CUSTOMERS` | Tăng/giảm cho vay khách hàng | `tanggiamcackhoanchovaykhachhang` |  |
| `CF_CHANGE_IN_CUSTOMER_DEPOSITS` | Tăng/giảm tiền gửi của khách hàng | `tanggiamtienguicuakhachhang` |  |
| `CF_INTEREST_RECEIVED` | Thu nhập lãi và các khoản tương tự nhận được | `thunhaplaivacackhoantuongduong` |  |
| `CF_EFFECT_OF_EXCHANGE_RATE_CHANGES` | Ảnh hưởng của thay đổi tỷ giá | `anhhuongcuathaydoitygiahoidoaiquydoingoaite`, `anhhuongcuachenhlechtygia`, `anhhuongcuathaydoitygiahoidoai` |  |
| `CF_CASH_AT_BEGINNING` | Tiền và tương đương tiền đầu kỳ | `tienvatuongduongtiendaunam`, `tienvatuongduongtiendauky`, `tienvacackhoantuongduongtiendauky` |  |
| `CF_CASH_AT_END` | Tiền và tương đương tiền cuối kỳ | `tienvatuongduongtiencuoinam`, `tienvatuongduongtiencuoiky`, `tienvacackhoantuongduongtiencuoiky` |  |

## 3. Mã dùng trong FA nhưng không có nguồn FHSC

Thuyết minh ngân hàng, Open API không cung cấp; tỷ số dùng chúng luôn `MISSING_INPUT`:

- `NT_BS_CURRENT_DEPOSITS`
- `NT_BS_DEPOSITS_FOR_SPECIAL_PURPOSES`
- `NT_BS_MARGIN_DEPOSITS`
- `NT_BS_NPL`
- `NT_GENERAL_CAR`
