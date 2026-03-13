# Libraries
##################################################

import csv

##################################################

final_data = []
temp_data = []

with open('eth_data.csv', 'r') as source:
    reader = list(csv.reader(source))

for r in reader:
    temp_data.append([r[0], r[3], r[4], r[5], r[6]])

'''
for i in range(len(temp_data)):
    if i != 0 and float(temp_data[i][0]) - float(temp_data[i-1][0]) != 60:
        final_data = [temp_data[i]]
    else:
        final_data.append(temp_data[i])
'''

print(final_data)

with open('eth_data - Copy.csv', 'w') as output:
    write = csv.writer(output)

    write.writerows(final_data)


