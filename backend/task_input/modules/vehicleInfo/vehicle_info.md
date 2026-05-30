在当前文件目录中进行开发，开发模板可参考crud_Demo。

## 功能：该模块名称车辆信息，要求实现车辆信息的增删改查操作。

功能描述：

（1）、该模块主要涉及两个表。这两个表为1对多的设计。input_vehicle_Basic中一条数据，可对应input_vehicle_module多条数据记录。

表1名称为：input_vehicle_Basic，涉及的核心字段

| 字段名称        | 类型          | 描述          |
| --------------- | ------------- | ------------- |
| id              | bigInt        | id字段        |
| product_type    | varchar       | 产品类别      |
| platform        | varchar       | 平台          |
| model_type      | varchar       | 机型          |
| dispatch_number | varchar       | 出场编号      |
| dimension       | varchar       | 长\*宽\*高(m) |
| weight          | decimal(10,2) | 整机重量      |
| axle_load       | varchar       | 前/后轴荷     |
| wheel_load      | varchar       | 前/后轮荷     |
| center          | varchar       | 质心参数      |

表2名称为：input_vehicle_module，涉及的核心字段

| 字段名称      | 类型    | 描述                    |
| ------------- | ------- | ----------------------- |
| id            | bigint  | id字段                  |
| module_name   | varchar | 模块名称                |
| module_param  | varchar | 模块参数                |
| param_value   | varchar | 参数值                  |
| basic_info_id | bigint  | input_vehicle_Basic主键 |

（2）、前端可采用fast-crud或者vue3+elementplus进行实现。生成的前端文件，存储于/web/src/views/task_input/vehicleInfo目录下。

（3）、前端页面要求：

1.    前端页面为传统的表格于表单的增删改查页面。在表格中主要显示input_vehicle_Basic主表内容，表2可通过点击右侧按钮查看模块参数，进行显示。新增数据、修改数据、查看数据均可以看到主表以及副表所有内容。
2.    右侧操作栏，通过点击查看、新增、修改，可弹出一个抽屉组件，或者对话框组件进行设计。
3.    不要将所有前端代码写在一个vue文件中，要有组件拆分的概念。