from rich.console import Console
from rich.table import Table
from rich.live import Live
from rich.align import Align

def print_live_table(data_generator):
    """
    专门负责动态打印表格的渲染函数
    接收一个生成器（data_generator）作为数据源
    """
    console = Console()
    table = Table(show_header=True, header_style="bold cyan")
    
    # 初始化表头
    table.add_column("序号", width=4, justify="center") 
    table.add_column("块名", width=6, justify="center") 
    table.add_column("TAG", width=6, justify="center")  
    table.add_column(Align("内容", align="center"), width=20, justify="left")  
    # table.add_column(Align("标记坐标", align="center"), width=25, justify="right") 
    table.add_column(Align("边长1", align="center"), width=8, justify="right") 
    table.add_column(Align("边长2", align="center"), width=8, justify="right") 
    table.add_column(Align("边长比", align="center"), width=10, justify="right") 
    # table.add_column(Align("外框尺寸", align="center"), width=25, justify="right") 

    # 启动 Live 面板，并消费生成器吐出来的数据
    with Live(table, refresh_per_second=10, console=console):
        for row_data in data_generator:
            # 拿到一条数据，就塞进表格一行
            table.add_row(*row_data)